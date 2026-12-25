"""Experimental residual correction with a separate, unchanged site ledger."""
from dataclasses import replace
from random import Random

from .degradation import LinearAgingModel
from .health import FEATURES, _matrix, analyze_predictions, clip, fit_predictors, metrics, next_checkups, split_cells
from .robust_experiment import evaluate_robust


def evaluate_hybrid(checkups, seed=11031):
    """Keep the original split, fit residuals on train and explain on validation."""
    from sklearn.linear_model import Ridge
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import StandardScaler

    roles = split_cells(next_checkups(checkups),seed)
    train, validation = roles["train"], roles["validation"]
    categories = tuple(sorted({r.protocol for r in train}))
    model = make_pipeline(StandardScaler(),Ridge(alpha=1))
    model.fit(_matrix(train,categories),[r.observed_soh-r.physics for r in train])

    def hybrid(rows):
        corrections = model.predict(_matrix(rows,categories))
        return [clip(r.physics+delta,clip(r.features[0])) for r,delta in zip(rows,corrections)]

    predictors = fit_predictors(roles,seed)
    predictors["Hybrid residual Ridge"] = hybrid
    report = analyze_predictions(roles,predictors,seed)
    base_error = metrics(validation,hybrid(validation))["mae_pp"]
    rng = Random(seed)
    importance = {}
    for index, name in enumerate((*FEATURES,"protocol")):
        deltas = []
        for _ in range(5):
            permuted = list(validation)
            pool = [r.protocol if index==len(FEATURES) else r.features[index] for r in validation]
            rng.shuffle(pool)
            for j,(row,value) in enumerate(zip(validation,pool)):
                if index==len(FEATURES):
                    permuted[j] = replace(row,protocol=value)
                else:
                    features = list(row.features)
                    features[index] = value
                    permuted[j] = replace(row,features=tuple(features))
            deltas.append(metrics(validation,hybrid(permuted))["mae_pp"]-base_error)
        importance[name] = sum(deltas)/len(deltas)

    sample = roles["test"][0]
    estimated = hybrid((sample,))[0]
    bounds = report["applicability"]["training_bounds"]
    changes = {}
    for i,name in enumerate(FEATURES):
        lo,hi = bounds[i]
        features = list(sample.features)
        target = max(lo,min(hi,features[i]+.05*(hi-lo)))
        features[i] = target
        result = hybrid((replace(sample,features=tuple(features)),))[0]
        changes[name] = dict(at=sample.features[i],alternative=target,delta_pp=100*(result-estimated))
    report["explanation"] = dict(validation_mae_increase_pp=importance, cell=sample.cell, origin=sample.origin,
        physical_soh=sample.physics, hybrid_soh=estimated, local_sensitivity=changes)
    report["dispatch_qualification"] = "Unavailable: no qualified mapping from cell Ah forecasts to BESS pack wear."
    return report


def compare_wear_assumptions(config, robust, selection, adaptive):
    """Compare engineering hypotheses on matched draws without transferring cell ML to a pack."""
    scenarios = {
        "Day 06 hypothesis": LinearAgingModel(),
        "Higher cycle wear hypothesis": LinearAgingModel(cycle_loss_per_efc=.001),
    }
    studies = {}
    for label, aging in scenarios.items():
        report,_ = evaluate_robust(replace(config,aging=aging),robust,selection,adaptive)
        studies[label] = report
    first,second = studies.values()
    n = config.uncertainty.count
    pairs = zip(first["scenarios"][:n],second["scenarios"][:n],strict=True)
    values = [(a,b) for a,b in pairs]
    changes = {}
    for name in first["robust_summary"]:
        common = [(a["results"][name],b["results"][name]) for a,b in values
                  if "operating_cost" in a["results"][name] and "operating_cost" in b["results"][name]]
        count = len(common)
        changes[name] = dict(pairs=count,
          cost_difference=sum(b["operating_cost"]-a["operating_cost"] for a,b in common)/count if count else None,
          wear_difference=sum(b["incremental_wear"]-a["incremental_wear"] for a,b in common)/count if count else None)
    return dict(studies=studies,changes=changes, source="Hypothetical pack wear sensitivity; same issued and realized profiles.")
