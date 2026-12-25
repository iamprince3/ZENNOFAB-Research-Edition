"""Cell-disjoint, chronological next-checkup capacity forecasting."""
from collections import defaultdict
from dataclasses import dataclass
from math import ceil
from random import Random

from .degradation import AgingModelContext, LinearAgingModel

FEATURES = ("current_soh","last_change","elapsed_days","trailing_hours","trailing_ah_equivalent_cycles")
BASELINES = ("Persistence","Empirical aging")


@dataclass(frozen=True)
class Example:
    cell: str
    protocol: str
    origin: int
    target: int
    features: tuple
    observed_soh: float

    @property
    def physics(self):
        current, _, _, hours, cycles = self.features
        calendar, cycle = LinearAgingModel().capacity_fade(AgingModelContext(hours, hours/2, cycles, 25.0))
        return min(1.0,max(0.0,current-calendar-cycle))


def next_checkups(checkups):
    """Use only already completed measurements as predictors of the next scheduled RPT."""
    by_cell = defaultdict(list)
    for row in checkups:
        by_cell[row.cell].append(row)
    examples = []
    for cell, rows in sorted(by_cell.items()):
        first = rows[0]
        for old, now, future in zip(rows, rows[1:], rows[2:]):
            if now.ordinal!=old.ordinal+1 or future.ordinal!=now.ordinal+1:
                continue
            current = now.capacity_ah/first.capacity_ah
            features = (current,current-old.capacity_ah/first.capacity_ah, now.elapsed_h/24,
                        now.elapsed_h-old.elapsed_h,(now.discharged_ah-old.discharged_ah)/first.capacity_ah)
            examples.append(Example(cell,now.protocol,now.ordinal,future.ordinal,features,
                                    future.capacity_ah/first.capacity_ah))
    return tuple(examples)


def split_cells(examples, seed=11031):
    """Within each recorded protocol assign entire cells to separate roles."""
    groups = defaultdict(set)
    for example in examples:
        groups[example.protocol].add(example.cell)
    if any(len(cells)<4 for cells in groups.values()) or not groups:
        raise ValueError("Each modeled protocol needs at least four distinct cells with consecutive checkups.")
    rng = Random(seed)
    roles = {name:set() for name in ("train","validation","calibration","test")}
    for _, names in sorted(groups.items()):
        cells = sorted(names)
        rng.shuffle(cells)
        roles["validation"].add(cells[0])
        roles["calibration"].add(cells[1])
        roles["test"].add(cells[2])
        roles["train"].update(cells[3:])
    return {name: tuple(x for x in examples if x.cell in cells) for name,cells in roles.items()}


def metrics(rows, estimates):
    """Equal weight per cell, with squared errors averaged before the root."""
    errors = defaultdict(list)
    for row, prediction in zip(rows,estimates,strict=True):
        errors[row.cell].append(prediction-row.observed_soh)
    count = len(errors)
    return dict(cells=count, pairs=len(rows),
        mae_pp=100*sum(sum(abs(e) for e in es)/len(es) for es in errors.values())/count,
        rmse_pp=100*(sum(sum(e*e for e in es)/len(es) for es in errors.values())/count)**.5,
        bias_pp=100*sum(sum(es)/len(es) for es in errors.values())/count)


def conformal_radius(rows, estimates, confidence=.90):
    """Use the largest absolute error per independent calibration cell."""
    peaks = defaultdict(float)
    for row, y in zip(rows,estimates,strict=True):
        peaks[row.cell] = max(peaks[row.cell],abs(y-row.observed_soh))
    scores = sorted(peaks.values())
    rank = ceil((len(scores)+1)*confidence)
    return scores[rank-1] if 0 < rank <= len(scores) else None


def _matrix(rows, categories):
    return [list(r.features)+[float(r.protocol==p) for p in categories] for r in rows]


def models(seed):
    """Fit small CPU models using the deployed scikit-learn runtime."""
    from sklearn.ensemble import GradientBoostingRegressor, RandomForestRegressor
    from sklearn.linear_model import Ridge
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import StandardScaler

    return {
        "Ridge":make_pipeline(StandardScaler(),Ridge(alpha=1)),
        "Random Forest":RandomForestRegressor(n_estimators=60,max_depth=7,min_samples_leaf=8,n_jobs=1,random_state=seed),
        "Gradient Boosting":GradientBoostingRegressor(n_estimators=60,max_depth=2,min_samples_leaf=8,random_state=seed),
    }


def clip(value, ceiling=1.0):
    return min(ceiling,max(0.,float(value)))


def fit_predictors(splits, seed):
    """Preprocessing and all learned coefficients are fitted on training cells only."""
    train = splits["train"]
    categories = tuple(sorted({r.protocol for r in train}))
    design = _matrix(train,categories)
    predictors = {"Persistence":lambda rows: [clip(r.features[0]) for r in rows],
                  "Empirical aging":lambda rows: [r.physics for r in rows]}
    for name, estimator in models(seed).items():
        estimator.fit(design,[r.observed_soh for r in train])
        predictors[name] = lambda rows,model=estimator: [clip(z) for z in model.predict(_matrix(rows,categories))]
    return predictors


def analyze_predictions(splits, predictors, seed):
    """Select on validation, calibrate separately, then evaluate every model on test cells."""
    val, cal, test = (splits[name] for name in ("validation","calibration","test"))
    validation = {key:metrics(val, fn(val)) for key,fn in predictors.items()}
    selected = min(validation,key=lambda key:validation[key]["mae_pp"])
    test_predictions = {key:fn(test) for key,fn in predictors.items()}
    test_metrics = {key:metrics(test,values) for key,values in test_predictions.items()}
    radius = conformal_radius(cal,predictors[selected](cal))
    predicted = test_predictions[selected]
    covered = defaultdict(list)
    lower,upper = [],[]
    if radius is not None:
        for row,y in zip(test,predicted):
            lower.append(max(0,y-radius))
            # Measurement noise can make normalized capacity exceed its first RPT value.
            upper.append(y+radius)
            covered[row.cell].append(lower[-1]<=row.observed_soh<=upper[-1])
    training = splits["train"]
    bounds = [(min(r.features[i] for r in training),max(r.features[i] for r in training))
              for i in range(len(FEATURES))]
    allowed = {r.protocol for r in training}
    flags = [r.protocol not in allowed or any(not lo<=value<=hi for value,(lo,hi) in zip(r.features,bounds))
             for r in test]
    return dict(seed=seed,horizon="Next scheduled reference performance test (~3.5 days in UConn)",
        split={name:sorted({r.cell for r in rows}) for name,rows in splits.items()}, validation=validation,
        test=test_metrics, selected=selected, applicability=dict(features=FEATURES,training_bounds=bounds,
        training_protocols=sorted(allowed),flagged_pairs=sum(flags)),
        interval=dict(confidence=.90,radius_pp=100*radius if radius is not None else None,
        row_coverage=(sum(sum(x) for x in covered.values())/len(test)) if covered else None,
        cell_coverage=(sum(all(x) for x in covered.values())/len(covered)) if covered else None),
        test_predictions=[dict(cell=r.cell,protocol=r.protocol,origin=r.origin,target=r.target,
          measured=r.observed_soh,ood=flags[i],low=lower[i] if radius is not None else None,
          high=upper[i] if radius is not None else None,
          predictions={key:values[i] for key,values in test_predictions.items()}) for i,r in enumerate(test)])


def evaluate_health(checkups, seed=11031):
    split = split_cells(next_checkups(checkups),seed)
    return analyze_predictions(split,fit_predictors(split,seed),seed)
