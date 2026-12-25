import React, { Component, useEffect, useMemo, useRef, useState } from "react";
import { Canvas, useThree } from "@react-three/fiber";
import { Grid, OrbitControls } from "@react-three/drei";
import * as THREE from "three";
import type { GraphicsQuality } from "../store/workspaceStore";
import type { SpatialEdge, SpatialNode } from "../types/zenno";

interface SpatialCanvasProps {
  nodes: SpatialNode[];
  edges: SpatialEdge[];
  selectedId: string | null;
  onSelectNode: (id: string) => void;
  viewPreset: "perspective" | "isometric" | "top";
  heatmapMode: "none" | "voltage" | "loading";
  powerflow: Record<string, any> | null;
  graphicsQuality: GraphicsQuality;
  force2D?: boolean;
  dark: boolean;
  playingTime: boolean;
  timeStepIndex: number;
  activeTsStep?: Record<string, any> | null;
}

class WebGLErrorBoundary extends Component<
  { fallback: React.ReactNode; children: React.ReactNode },
  { hasError: boolean }
> {
  constructor(props: any) {
    super(props);
    this.state = { hasError: false };
  }
  static getDerivedStateFromError() {
    return { hasError: true };
  }
  render() {
    if (this.state.hasError) return this.props.fallback;
    return this.props.children;
  }
}

function canCreateWebGL(): boolean {
  try {
    const c = document.createElement("canvas");
    return Boolean(c.getContext("webgl2") || c.getContext("webgl"));
  } catch {
    return false;
  }
}

function getHeatmapColor(
  node: SpatialNode,
  heatmapMode: "none" | "voltage" | "loading",
  busMap: Map<string, any>,
  fallback: string
): string {
  if (heatmapMode === "none") return fallback;
  const b = busMap.get(node.id);
  if (!b) return "#94A3B8";
  if (heatmapMode === "voltage") {
    const v = Number(b.v_pu ?? 1.0);
    if (v < 0.95 || v > 1.05) return "#EF4444";
    if (v < 0.975 || v > 1.025) return "#F59E0B";
    return "#10B981";
  }
  const pAbs = Math.abs(Number(b.p_kw ?? 0));
  if (pAbs > 150) return "#EF4444";
  if (pAbs > 80) return "#F59E0B";
  return "#06B6D4";
}

function getBranchColor(edge: SpatialEdge, brMap: Map<string, any>, heatmapMode: "none" | "voltage" | "loading"): string {
  if (!edge.in_service) return "#94A3B8";
  const br = brMap.get(edge.id);
  if (!br) return "#10B981";
  if (heatmapMode !== "none") {
    const ld = Number(br.loading_pct ?? 0);
    if (ld > 100) return "#EF4444";
    if (ld > 70) return "#F59E0B";
    return "#10B981";
  }
  return "#06B6D4";
}

const CameraRig: React.FC<{ preset: "perspective" | "isometric" | "top" }> = ({ preset }) => {
  const { camera, invalidate } = useThree();
  useEffect(() => {
    if (preset === "top") {
      camera.position.set(0, 22, 0.01);
    } else if (preset === "isometric") {
      camera.position.set(14, 14, 14);
    } else {
      camera.position.set(12, 9, 13);
    }
    camera.lookAt(0, 0, 0);
    invalidate();
  }, [preset, camera, invalidate]);
  return null;
};

const ProceduralNodeMesh: React.FC<{
  node: SpatialNode;
  selected: boolean;
  color: string;
  onSelect: () => void;
}> = ({ node, selected, color, onSelect }) => {
  const t = node.type;
  const pos = node.position || [0, 0, 0];
  const rot = node.rotation || [0, 0, 0];
  const scl = node.scale || [1, 1, 1];
  const emissive = selected ? "#10B981" : "#000000";
  const emissiveIntensity = selected ? 0.35 : 0;

  return (
    <group
      position={pos}
      rotation={rot}
      scale={scl}
      onClick={(e) => {
        e.stopPropagation();
        onSelect();
      }}
    >
      {/* Selection ring */}
      {selected && (
        <mesh position={[0, 0.05, 0]} rotation={[-Math.PI / 2, 0, 0]}>
          <ringGeometry args={[1.25, 1.45, 24]} />
          <meshBasicMaterial color="#10B981" />
        </mesh>
      )}

      {t === "solar_pv" ? (
        <group>
          <mesh position={[-0.6, 0.5, 0]} rotation={[0.35, 0, 0]}>
            <boxGeometry args={[1.1, 0.08, 1.6]} />
            <meshStandardMaterial color={color} emissive={emissive} emissiveIntensity={emissiveIntensity} />
          </mesh>
          <mesh position={[0.6, 0.5, 0]} rotation={[0.35, 0, 0]}>
            <boxGeometry args={[1.1, 0.08, 1.6]} />
            <meshStandardMaterial color={color} emissive={emissive} emissiveIntensity={emissiveIntensity} />
          </mesh>
        </group>
      ) : t === "wind_turbine" ? (
        <group>
          <mesh position={[0, 1.4, 0]}>
            <cylinderGeometry args={[0.1, 0.22, 2.8, 10]} />
            <meshStandardMaterial color="#E2E8F0" />
          </mesh>
          <mesh position={[0, 2.7, 0.22]}>
            <boxGeometry args={[0.28, 0.26, 0.55]} />
            <meshStandardMaterial color={color} emissive={emissive} emissiveIntensity={emissiveIntensity} />
          </mesh>
          {[0, (2 * Math.PI) / 3, (4 * Math.PI) / 3].map((ang, i) => (
            <mesh key={i} position={[Math.sin(ang) * 0.65, 2.7 + Math.cos(ang) * 0.65, 0.48]} rotation={[0, 0, -ang]}>
              <boxGeometry args={[0.11, 1.3, 0.04]} />
              <meshStandardMaterial color="#F8FAFC" />
            </mesh>
          ))}
        </group>
      ) : t === "battery_container" || t === "battery_bank" ? (
        <group>
          <mesh position={[0, 0.6, 0]}>
            <boxGeometry args={[2.2, 1.2, 1.1]} />
            <meshStandardMaterial color={color} emissive={emissive} emissiveIntensity={emissiveIntensity} />
          </mesh>
          <mesh position={[0, 1.24, 0]}>
            <boxGeometry args={[1.9, 0.08, 0.35]} />
            <meshStandardMaterial color="#06B6D4" emissive="#06B6D4" emissiveIntensity={0.35} />
          </mesh>
        </group>
      ) : t === "utility_grid" || t === "transformer" ? (
        <group>
          <mesh position={[0, 0.9, 0]}>
            <cylinderGeometry args={[0.55, 0.72, 1.8, 8]} />
            <meshStandardMaterial color={color} emissive={emissive} emissiveIntensity={emissiveIntensity} />
          </mesh>
          <mesh position={[0, 1.95, 0]}>
            <boxGeometry args={[0.8, 0.2, 0.8]} />
            <meshStandardMaterial color="#F59E0B" />
          </mesh>
        </group>
      ) : t === "bus" ? (
        <mesh position={[0, 0.45, 0]}>
          <boxGeometry args={[1.8, 0.24, 0.36]} />
          <meshStandardMaterial color={color} emissive={emissive} emissiveIntensity={emissiveIntensity} />
        </mesh>
      ) : t === "ev_station" ? (
        <group>
          <mesh position={[0, 0.95, 0]}>
            <boxGeometry args={[2.0, 0.14, 1.2]} />
            <meshStandardMaterial color="#047857" />
          </mesh>
          <mesh position={[-0.6, 0.45, 0]}>
            <boxGeometry args={[0.25, 0.9, 0.25]} />
            <meshStandardMaterial color={color} emissive={emissive} emissiveIntensity={emissiveIntensity} />
          </mesh>
          <mesh position={[0.6, 0.45, 0]}>
            <boxGeometry args={[0.25, 0.9, 0.25]} />
            <meshStandardMaterial color={color} emissive={emissive} emissiveIntensity={emissiveIntensity} />
          </mesh>
        </group>
      ) : t === "road" || t === "green_space" ? (
        <mesh position={[0, 0.03, 0]}>
          <boxGeometry args={[5.5, 0.06, 1.4]} />
          <meshStandardMaterial color={t === "green_space" ? "#10B981" : "#64748B"} opacity={0.45} transparent />
        </mesh>
      ) : (
        <mesh position={[0, 0.75, 0]}>
          <boxGeometry args={[2.1, 1.5, 1.8]} />
          <meshStandardMaterial color={color} emissive={emissive} emissiveIntensity={emissiveIntensity} />
        </mesh>
      )}
    </group>
  );
};

const PowerEdgeLine: React.FC<{
  from: [number, number, number];
  to: [number, number, number];
  color: string;
  flowSignedKw: number;
  playingTime: boolean;
  timeStepIndex: number;
}> = ({ from, to, color, flowSignedKw, playingTime, timeStepIndex }) => {
  const geom = useMemo(() => {
    const pts = [new THREE.Vector3(from[0], 0.35, from[2]), new THREE.Vector3(to[0], 0.35, to[2])];
    return new THREE.BufferGeometry().setFromPoints(pts);
  }, [from, to]);

  const phase = playingTime ? ((timeStepIndex % 8) / 8) : 0.5;
  const tPos = flowSignedKw >= 0 ? phase : 1 - phase;
  const mx = from[0] + (to[0] - from[0]) * tPos;
  const mz = from[2] + (to[2] - from[2]) * tPos;

  return (
    <group>
      <primitive object={new THREE.Line(geom, new THREE.LineBasicMaterial({ color }))} />
      {Math.abs(flowSignedKw) > 0.2 && (
        <mesh position={[mx, 0.38, mz]}>
          <sphereGeometry args={[0.14, 8, 8]} />
          <meshBasicMaterial color={color} />
        </mesh>
      )}
    </group>
  );
};

/** Guaranteed 2D SVG CAD Fallback when WebGL is disabled or unavailable (Section 45 / 51). */
export const Spatial2DFallback: React.FC<SpatialCanvasProps> = ({
  nodes,
  edges,
  selectedId,
  onSelectNode,
  heatmapMode,
  powerflow,
  dark,
}) => {
  const nodeMap = new Map(nodes.map((n) => [n.id, n]));
  const busMap = new Map<string, any>(((powerflow?.buses as any[]) || []).map((b) => [b.id, b]));
  const brMap = new Map<string, any>(((powerflow?.branches as any[]) || []).map((b) => [b.id, b]));

  const mapX = (x: number) => 430 + x * 36;
  const mapY = (z: number) => 220 + z * 28;

  return (
    <div
      data-testid="spatial-2d-fallback"
      className="w-full h-[440px] rounded-xl border border-[#DCE2E7] dark:border-[#304047] bg-[#F5F6F8] dark:bg-[#10171C] overflow-hidden relative"
    >
      <div className="absolute top-3 left-3 z-10 px-2.5 py-1 rounded-md bg-white/90 dark:bg-[#182329]/90 border border-[#DCE2E7] dark:border-[#304047] text-[10px] font-mono text-[#047857] dark:text-[#10B981]">
        2D SPATIAL ENGINEERING PLAN VIEW
      </div>
      <svg viewBox="0 0 860 440" className="w-full h-full">
        {edges.map((e) => {
          const u = nodeMap.get(e.from);
          const v = nodeMap.get(e.to);
          if (!u || !v) return null;
          const col = getBranchColor(e, brMap, heatmapMode);
          return (
            <line
              key={e.id}
              x1={mapX(u.position[0])}
              y1={mapY(u.position[2])}
              x2={mapX(v.position[0])}
              y2={mapY(v.position[2])}
              stroke={col}
              strokeWidth={e.in_service ? 2.5 : 1.5}
              strokeDasharray={e.in_service ? undefined : "5 5"}
            />
          );
        })}

        {nodes.map((n) => {
          const cx = mapX(n.position[0]);
          const cy = mapY(n.position[2]);
          const sel = n.id === selectedId;
          const isDecor = n.type === "road" || n.type === "green_space" || n.type === "building_decor";
          const col = isDecor ? "#94A3B8" : getHeatmapColor(n, heatmapMode, busMap, "#047857");
          const bInfo = busMap.get(n.id);
          return (
            <g key={n.id} onClick={() => onSelectNode(n.id)} style={{ cursor: "pointer" }}>
              <rect
                x={cx - 34}
                y={cy - 18}
                width={68}
                height={36}
                rx={8}
                fill={dark ? "#182329" : "#FFFFFF"}
                stroke={sel ? "#10B981" : col}
                strokeWidth={sel ? 3 : 1.8}
                strokeDasharray={isDecor ? "3 3" : undefined}
              />
              <text x={cx} y={cy - 2} textAnchor="middle" fill={dark ? "#E8EDF0" : "#151D24"} fontSize="9.5" fontWeight="700">
                {n.name.slice(0, 14)}
              </text>
              <text x={cx} y={cy + 10} textAnchor="middle" fill={col} fontSize="8.5" fontFamily="monospace">
                {bInfo ? `${bInfo.v_pu} pu` : isDecor ? "DECOR" : n.type}
              </text>
            </g>
          );
        })}
      </svg>
    </div>
  );
};

export const SpatialCanvas3D: React.FC<SpatialCanvasProps> = (props) => {
  const [webglSupported] = useState(() => canCreateWebGL());
  const dpr: [number, number] =
    props.graphicsQuality === "LOW" ? [1, 1] : props.graphicsQuality === "HIGH" ? [1, 2] : [1, 1.5];

  if (props.force2D || !webglSupported) {
    return <Spatial2DFallback {...props} />;
  }

  const tsLoadScale = props.activeTsStep && typeof props.activeTsStep.load_kw === "number" ? props.activeTsStep.load_kw : null;
  const busMap = new Map<string, any>(((props.powerflow?.buses as any[]) || []).map((b) => [b.id, b]));
  const brMap = new Map<string, any>(((props.powerflow?.branches as any[]) || []).map((b) => [b.id, b]));
  const nodeMap = new Map(props.nodes.map((n) => [n.id, n]));

  const defaultColorFor = (t: string) => {
    if (t === "solar_pv") return "#0284C7";
    if (t === "wind_turbine") return "#06B6D4";
    if (t === "battery_container" || t === "battery_bank") return "#10B981";
    if (t === "utility_grid" || t === "transformer") return "#F59E0B";
    if (t === "ev_station") return "#059669";
    if (t === "road" || t === "green_space" || t === "building_decor") return "#64748B";
    return "#334155";
  };

  return (
    <WebGLErrorBoundary fallback={<Spatial2DFallback {...props} />}>
      <div
        data-testid="spatial-3d-canvas"
        className="w-full h-[440px] rounded-xl border border-[#DCE2E7] dark:border-[#304047] overflow-hidden relative bg-[#EEF2F6] dark:bg-[#10171C]"
      >
        <Canvas
          frameloop="demand"
          dpr={dpr}
          camera={{ position: [12, 9, 13], fov: 46, near: 0.1, far: 200 }}
        >
          <color attach="background" args={[props.dark ? "#10171C" : "#F0F4F8"]} />
          <ambientLight intensity={props.graphicsQuality === "HIGH" ? 0.75 : 0.9} />
          <directionalLight position={[12, 18, 10]} intensity={0.85} />
          <CameraRig preset={props.viewPreset} />
          <OrbitControls makeDefault enableDamping dampingFactor={0.08} maxPolarAngle={Math.PI / 2 - 0.05} />
          <Grid
            args={[32, 32]}
            cellColor={props.dark ? "#1E2E35" : "#CBD5E1"}
            sectionColor={props.dark ? "#304047" : "#94A3B8"}
            position={[0, 0, 0]}
          />

          {props.edges.map((e) => {
            const u = nodeMap.get(e.from);
            const v = nodeMap.get(e.to);
            if (!u || !v) return null;
            const br = brMap.get(e.id);
            return (
              <PowerEdgeLine
                key={e.id}
                from={u.position}
                to={v.position}
                color={getBranchColor(e, brMap, props.heatmapMode)}
                flowSignedKw={tsLoadScale !== null && e.from === "grid" ? tsLoadScale : Number(br?.p_from_kw ?? 0)}
                playingTime={props.playingTime && Boolean(props.activeTsStep)}
                timeStepIndex={props.timeStepIndex}
              />
            );
          })}

          {props.nodes.map((n) => (
            <ProceduralNodeMesh
              key={n.id}
              node={n}
              selected={n.id === props.selectedId}
              color={getHeatmapColor(n, props.heatmapMode, busMap, defaultColorFor(n.type))}
              onSelect={() => props.onSelectNode(n.id)}
            />
          ))}
        </Canvas>
      </div>
    </WebGLErrorBoundary>
  );
};
