/* GLB-Dateien im Browser ändern. */

const HEADER = 12;
const CHUNK = 8;

/** Neues GLB ohne die Bauteile mit diesen Material-Indizes. Nur der JSON-Teil ändert sich,
    Materialien und ihre Indizes bleiben gleich. */
export function withoutParts(data, hidden) {
  const view = new DataView(data);
  const length = view.getUint32(HEADER, true);
  const model = JSON.parse(new TextDecoder().decode(new Uint8Array(data, HEADER + CHUNK, length)));
  const gone = new Set();
  model.nodes.forEach((node, index) => {
    if (node.mesh != null && hidden.has(model.meshes[node.mesh].primitives[0].material)) gone.add(index);
  });
  const keep = (list) => list.filter((index) => !gone.has(index));
  for (const node of model.nodes) {
    if (!node.children) continue;
    node.children = keep(node.children);
    if (!node.children.length) delete node.children; // leere Listen sind in glTF nicht erlaubt
  }
  for (const scene of model.scenes) scene.nodes = keep(scene.nodes);

  const text = new TextEncoder().encode(JSON.stringify(model));
  const padded = Math.ceil(text.length / 4) * 4;
  const rest = new Uint8Array(data, HEADER + CHUNK + length);
  const result = new Uint8Array(HEADER + CHUNK + padded + rest.length).fill(0x20);
  result.set(new Uint8Array(data, 0, HEADER + CHUNK));
  result.set(text, HEADER + CHUNK);
  result.set(rest, HEADER + CHUNK + padded);
  const header = new DataView(result.buffer);
  header.setUint32(8, result.length, true);
  header.setUint32(HEADER, padded, true);
  return result.buffer;
}
