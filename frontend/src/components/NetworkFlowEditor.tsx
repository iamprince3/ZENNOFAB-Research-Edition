import React, { useMemo } from "react";
import { Background, Controls, ReactFlow, type Connection, type Edge, type Node } from "@xyflow/react";
import "@xyflow/react/dist/style.css";
import type { SpatialEdge, SpatialNode } from "../types/zenno";

interface NetworkFlowEditorProps {
  nodes: SpatialNode[];
  edges: SpatialEdge[];
  powerflow: Record<string, any> | null;
  selectedId: string | null;
  onSelectNode: (id: string) => void;
  onAddEdge: (fromId: string, toId: string) => void;
  onToggleEdgeService: (edgeId: string) => void;
  dark: boolean;
}

export const NetworkFlowEditor: React.FC<NetworkFlowEditorProps> = ({
  nodes,
  edges,
  powerflow,
  selectedId,
  onSelectNode,
  onAddEdge,
  onToggleEdgeService,
  dark,
}) => {
  const busMap = new Map<string, any>(((powerflow?.buses as any[]) || []).map((b) => [b.id, b]));
  const brMap = new Map<string, any>(((powerflow?.branches as any[]) || []).map((b) => [b.id, b]));

  const flowNodes: Node[] = useMemo(
    () =>
      nodes
        .filter((n) => !["road", "green_space", "building_decor"].includes(n.type))
        .map((n) => {
          const b = busMap.get(n.id);
          const sel = n.id === selectedId;
          return {
            id: n.id,
            position: { x: 380 + n.position[0] * 38, y: 200 + n.position[2] * 34 },
            data: {
              label: (
                <div className="text-center leading-tight">
                  <div className="font-semibold text-[11px]">{n.name}</div>
                  <div className="font-mono text-[9px] text-[#047857] dark:text-[#10B981]">
                    {b ? `${b.v_pu} pu · ${b.p_kw} kW` : n.type}
                  </div>
                </div>
              ),
            },
            style: {
              background: dark ? "#182329" : "#FFFFFF",
              color: dark ? "#E8EDF0" : "#151D24",
              border: sel ? "2px solid #10B981" : `1px solid ${dark ? "#304047" : "#DCE2E7"}`,
              borderRadius: "10px",
              padding: "6px 10px",
              width: 155,
            },
          };
        }),
    [nodes, powerflow, selectedId, dark]
  );

  const flowEdges: Edge[] = useMemo(
    () =>
      edges.map((e) => {
        const br = brMap.get(e.id);
        const ld = br ? `${br.loading_pct}%` : `${e.rating_kva} kVA`;
        const stroke = !e.in_service ? "#94A3B8" : br?.overloaded ? "#EF4444" : "#06B6D4";
        return {
          id: e.id,
          source: e.from,
          target: e.to,
          label: e.in_service ? ld : "OPEN",
          animated: Boolean(e.in_service && br && Math.abs(br.p_from_kw) > 0.5),
          style: { stroke, strokeWidth: e.in_service ? 2 : 1.5, strokeDasharray: e.in_service ? undefined : "5 5" },
        };
      }),
    [edges, powerflow]
  );

  const handleConnect = (params: Connection) => {
    if (params.source && params.target && params.source !== params.target) {
      onAddEdge(params.source, params.target);
    }
  };

  return (
    <div
      data-testid="electrical-network-editor"
      className="w-full h-[440px] rounded-xl border border-[#DCE2E7] dark:border-[#304047] overflow-hidden"
    >
      <ReactFlow
        nodes={flowNodes}
        edges={flowEdges}
        onNodeClick={(_, node) => onSelectNode(node.id)}
        onEdgeClick={(_, edge) => onToggleEdgeService(edge.id)}
        onConnect={handleConnect}
        fitView
      >
        <Background color={dark ? "#304047" : "#CBD5E1"} gap={18} />
        <Controls />
      </ReactFlow>
    </div>
  );
};
