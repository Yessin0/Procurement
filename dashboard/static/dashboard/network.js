"use strict";
/* Draws a cluster (nodes = suppliers, edges = shared buyers) with vis-network. */

function renderNetwork(element, nodes, edges) {
  const data = {
    nodes: new vis.DataSet(nodes.map(n => ({
      id: n.id, label: n.label, value: Math.max(n.contract_count, 1),
      title: `${n.id}: ${n.contract_count} contracts, ${n.n_buyers} buyers` }))),
    edges: new vis.DataSet(edges.map(e => ({
      from: e.source, to: e.target, value: e.weight, title: `${e.weight} shared buyer(s)` }))),
  };
  return new vis.Network(element, data, {
    nodes: { shape: "dot", scaling: { min: 6, max: 30 } },
    edges: { scaling: { min: 1, max: 6 }, color: { opacity: 0.5 } },
    physics: { stabilization: true },
  });
}