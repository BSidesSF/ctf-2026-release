(function () {
  const canvas = document.getElementById("view");
  const ctx = canvas.getContext("2d");
  const axInput = document.getElementById("ax");
  const ayInput = document.getElementById("ay");
  const azInput = document.getElementById("az");
  const keyInput = document.getElementById("key");
  const messageInput = document.getElementById("message");
  const encryptBtn = document.getElementById("encrypt-btn");
  const statusEl = document.getElementById("status");

  const phi = (1 + Math.sqrt(5)) / 2;
  const invPhi = 1 / phi;

  const vertices = [
    [-1, -1, -1],
    [-1, -1, 1],
    [-1, 1, -1],
    [-1, 1, 1],
    [1, -1, -1],
    [1, -1, 1],
    [1, 1, -1],
    [1, 1, 1],
    [0, -invPhi, -phi],
    [0, -invPhi, phi],
    [0, invPhi, -phi],
    [0, invPhi, phi],
    [-invPhi, -phi, 0],
    [-invPhi, phi, 0],
    [invPhi, -phi, 0],
    [invPhi, phi, 0],
    [-phi, 0, -invPhi],
    [phi, 0, -invPhi],
    [-phi, 0, invPhi],
    [phi, 0, invPhi],
  ];

  const edgeThreshold = 1.24;
  const edges = [];
  const edgeSet = new Set();
  for (let i = 0; i < vertices.length; i += 1) {
    for (let j = i + 1; j < vertices.length; j += 1) {
      const d = dist(vertices[i], vertices[j]);
      if (d < edgeThreshold) {
        edges.push([i, j]);
        edgeSet.add(edgeKey(i, j));
      }
    }
  }

  const faces = computePentagonFaces(vertices, edgeSet);

  encryptBtn.addEventListener("click", encryptAndRender);
  messageInput.addEventListener("keydown", (event) => {
    if ((event.ctrlKey || event.metaKey) && event.key === "Enter") {
      encryptAndRender();
    }
  });

  encryptAndRender();

  async function encryptAndRender() {
    setStatus("Encrypting...");
    try {
      const payload = {
        key: keyInput.value,
        message: messageInput.value,
      };
      const res = await fetch("/api/encrypt", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      const data = await res.json();
      if (!res.ok) {
        throw new Error(data.error || "Request failed");
      }
      if (typeof data.sanitized_key === "string") {
        keyInput.value = data.sanitized_key;
      }
      if (typeof data.sanitized_message === "string") {
        messageInput.value = data.sanitized_message;
      }
      draw(
        readDegrees(axInput, 45),
        readDegrees(ayInput, 0),
        readDegrees(azInput, 0),
        data.dodecahedra || [],
      );
      if (Array.isArray(data.dodeca_debug_values)) {
        setStatus(`Chars used: ${data.sanitized_message.length} / 371 | Dodecahedra: ${data.count}`);
      } else {
        setStatus("Encrypted.");
      }
    } catch (err) {
      setStatus(`Error: ${err.message}`);
      draw(readDegrees(axInput, 45), readDegrees(ayInput, 0), readDegrees(azInput, 0), []);
    }
  }

  function setStatus(text) {
    statusEl.textContent = text;
  }

  function draw(axDeg, ayDeg, azDeg, dodecahedra) {
    const count = dodecahedra.length;
    const viewRaw = rotated(vertices, deg(axDeg), deg(ayDeg), deg(azDeg));
    const xyBounds = bounds2d(viewRaw);
    const xyCenter = [(xyBounds.minX + xyBounds.maxX) * 0.5, (xyBounds.minY + xyBounds.maxY) * 0.5];
    const view = viewRaw.map(([x, y, z]) => [x - xyCenter[0], y - xyCenter[1], z]);

    ctx.clearRect(0, 0, canvas.width, canvas.height);
    drawBackground(ctx, canvas.width, canvas.height);

    if (count === 0) {
      return;
    }

    const grid = Math.ceil(Math.sqrt(count));
    const cellW = canvas.width / grid;
    const cellH = canvas.height / grid;
    const cellSize = Math.min(cellW, cellH);

    const fitBounds = bounds2d(view);
    const spanX = fitBounds.maxX - fitBounds.minX;
    const spanY = fitBounds.maxY - fitBounds.minY;
    const pad = Math.max(1.5, cellSize * 0.015);
    const scale2d = Math.min((cellW - 2 * pad) / spanX, (cellH - 2 * pad) / spanY);
    const visibleLineWidth = clamp(scale2d * 0.016, 0.7, 4.2);
    const hiddenLineWidth = clamp(visibleLineWidth * 0.33, 0.35, 1.4);

    for (let i = 0; i < count; i += 1) {
      const row = Math.floor(i / grid);
      const col = i % grid;
      const centerX = (col + 0.5) * cellW;
      const centerY = (row + 0.5) * cellH;
      const projected = projectOrtho(view, centerX, centerY, scale2d);
      const facesMeta = annotateFaces(faces, view, projected);
      const colors = normalizeFaceColors(dodecahedra[i]);
      renderSingle(view, projected, facesMeta, colors, visibleLineWidth, hiddenLineWidth);
    }
  }

  function normalizeFaceColors(faceColors) {
    const fallback = "#6c757d";
    const out = new Array(12).fill(fallback);
    if (!Array.isArray(faceColors)) {
      return out;
    }
    for (let i = 0; i < 12; i += 1) {
      const c = faceColors[i];
      if (typeof c === "string" && c.length > 0) {
        out[i] = c;
      }
    }
    return out;
  }

  function renderSingle(view, projected, facesWithMeta, colors, visibleLineWidth, hiddenLineWidth) {
    const frontFaces = facesWithMeta.filter((f) => f.front);

    const edgeFaceMap = new Map();
    for (const face of facesWithMeta) {
      for (let i = 0; i < face.indices.length; i += 1) {
        const a = face.indices[i];
        const b = face.indices[(i + 1) % face.indices.length];
        const key = edgeKey(a, b);
        if (!edgeFaceMap.has(key)) {
          edgeFaceMap.set(key, []);
        }
        edgeFaceMap.get(key).push(face.front);
      }
    }

    frontFaces
      .sort((a, b) => a.depth - b.depth)
      .forEach((face) => {
        ctx.beginPath();
        traceFace(ctx, face.points);
        ctx.fillStyle = colors[face.id % 12];
        ctx.fill();
      });

    edges.forEach(([a, b]) => {
      const key = edgeKey(a, b);
      const faceFlags = edgeFaceMap.get(key) || [];
      let visible = faceFlags.some(Boolean);
      if (visible && isEdgeOccluded(a, b, view, projected, frontFaces)) {
        visible = false;
      }
      const p0 = projected[a];
      const p1 = projected[b];
      ctx.beginPath();
      ctx.moveTo(p0[0], p0[1]);
      ctx.lineTo(p1[0], p1[1]);
      if (visible) {
        ctx.strokeStyle = "rgba(255, 255, 255, 0.95)";
        ctx.lineWidth = visibleLineWidth;
      } else {
        ctx.strokeStyle = "rgba(210, 225, 245, 0.28)";
        ctx.lineWidth = hiddenLineWidth;
      }
      ctx.stroke();
    });
  }

  function annotateFaces(faceIds, vertsView, verts2d) {
    return faceIds.map((ids, idx) => {
      const pts3 = ids.map((i) => vertsView[i]);
      const c3 = centroid(pts3);
      const zScore = pts3.reduce((acc, p) => acc + p[2], 0) / pts3.length;
      return {
        id: idx,
        indices: ids,
        points: ids.map((i) => verts2d[i]),
        points3: pts3,
        front: zScore > 0,
        depth: c3[2],
      };
    });
  }

  function computePentagonFaces(verts, eSet) {
    const faceSets = [];
    const n = verts.length;
    for (let a = 0; a < n - 4; a += 1) {
      for (let b = a + 1; b < n - 3; b += 1) {
        for (let c = b + 1; c < n - 2; c += 1) {
          for (let d = c + 1; d < n - 1; d += 1) {
            for (let e = d + 1; e < n; e += 1) {
              const ids = [a, b, c, d, e];
              if (!planar(ids, verts)) {
                continue;
              }
              const degs = ids.map((id) => degreeInSet(id, ids, eSet));
              if (degs.some((x) => x !== 2) || !isConnected(ids, eSet)) {
                continue;
              }
              if (!hullFace(ids, verts)) {
                continue;
              }
              faceSets.push(orderFace(ids, verts));
            }
          }
        }
      }
    }
    return faceSets;
  }

  function isEdgeOccluded(a, b, verts3, verts2, frontFaceList) {
    const incident = new Set();
    for (const face of frontFaceList) {
      for (let i = 0; i < face.indices.length; i += 1) {
        const u = face.indices[i];
        const v = face.indices[(i + 1) % face.indices.length];
        if ((u === a && v === b) || (u === b && v === a)) {
          incident.add(face);
        }
      }
    }

    const ts = [0.25, 0.5, 0.75];
    let blocked = 0;

    for (const t of ts) {
      const px = lerp(verts2[a][0], verts2[b][0], t);
      const py = lerp(verts2[a][1], verts2[b][1], t);
      const x3 = lerp(verts3[a][0], verts3[b][0], t);
      const y3 = lerp(verts3[a][1], verts3[b][1], t);
      const z3 = lerp(verts3[a][2], verts3[b][2], t);

      for (const face of frontFaceList) {
        if (incident.has(face)) {
          continue;
        }
        if (!pointInConvexPolygon([px, py], face.points)) {
          continue;
        }
        const zFace = zOnPlaneAtXY(face.points3, x3, y3);
        if (zFace > z3 + 1e-5) {
          blocked += 1;
          break;
        }
      }
    }

    return blocked >= 2;
  }

  function rotated(verts, ax, ay, az) {
    const sx = Math.sin(ax);
    const cx = Math.cos(ax);
    const sy = Math.sin(ay);
    const cy = Math.cos(ay);
    const sz = Math.sin(az);
    const cz = Math.cos(az);

    return verts.map(([x0, y0, z0]) => {
      const x1 = x0;
      const y1 = y0 * cx - z0 * sx;
      const z1 = y0 * sx + z0 * cx;
      const x2 = x1 * cy + z1 * sy;
      const y2 = y1;
      const z2 = -x1 * sy + z1 * cy;
      const x3 = x2 * cz - y2 * sz;
      const y3 = x2 * sz + y2 * cz;
      const z3 = z2;
      return [x3, y3, z3];
    });
  }

  function projectOrtho(verts, centerX, centerY, scale2d) {
    return verts.map(([x, y]) => [centerX + x * scale2d, centerY - y * scale2d]);
  }

  function orderFace(ids, verts) {
    const points = ids.map((i) => verts[i]);
    const c = centroid(points);
    let n = cross(sub(points[1], points[0]), sub(points[2], points[0]));
    n = scale(n, 1 / mag(n));
    let axisU = sub(points[0], c);
    axisU = scale(axisU, 1 / mag(axisU));
    let axisV = cross(n, axisU);
    axisV = scale(axisV, 1 / mag(axisV));
    return ids
      .map((id) => {
        const v = sub(verts[id], c);
        const x = dot(v, axisU);
        const y = dot(v, axisV);
        return { id, angle: Math.atan2(y, x) };
      })
      .sort((a, b) => a.angle - b.angle)
      .map((p) => p.id);
  }

  function degreeInSet(v, ids, eSet) {
    let d = 0;
    for (const u of ids) {
      if (u !== v && eSet.has(edgeKey(v, u))) {
        d += 1;
      }
    }
    return d;
  }

  function isConnected(ids, eSet) {
    const set = new Set(ids);
    const stack = [ids[0]];
    const seen = new Set();
    while (stack.length) {
      const v = stack.pop();
      if (seen.has(v)) {
        continue;
      }
      seen.add(v);
      for (const u of set) {
        if (u !== v && eSet.has(edgeKey(u, v)) && !seen.has(u)) {
          stack.push(u);
        }
      }
    }
    return seen.size === ids.length;
  }

  function planar(ids, verts) {
    const p0 = verts[ids[0]];
    const p1 = verts[ids[1]];
    const p2 = verts[ids[2]];
    const n = cross(sub(p1, p0), sub(p2, p0));
    const nn = mag(n);
    if (nn < 1e-8) {
      return false;
    }
    const unit = scale(n, 1 / nn);
    for (let i = 3; i < ids.length; i += 1) {
      const p = verts[ids[i]];
      const d = dot(sub(p, p0), unit);
      if (Math.abs(d) > 1e-6) {
        return false;
      }
    }
    return true;
  }

  function hullFace(ids, verts) {
    const p0 = verts[ids[0]];
    const p1 = verts[ids[1]];
    const p2 = verts[ids[2]];
    let n = cross(sub(p1, p0), sub(p2, p0));
    const nn = mag(n);
    if (nn < 1e-8) {
      return false;
    }
    n = scale(n, 1 / nn);
    let pos = 0;
    let neg = 0;
    const faceSet = new Set(ids);
    for (let i = 0; i < verts.length; i += 1) {
      if (faceSet.has(i)) {
        continue;
      }
      const d = dot(sub(verts[i], p0), n);
      if (d > 1e-6) {
        pos += 1;
      }
      if (d < -1e-6) {
        neg += 1;
      }
      if (pos > 0 && neg > 0) {
        return false;
      }
    }
    return true;
  }

  function traceFace(context, pts) {
    context.moveTo(pts[0][0], pts[0][1]);
    for (let i = 1; i < pts.length; i += 1) {
      context.lineTo(pts[i][0], pts[i][1]);
    }
    context.closePath();
  }

  function drawBackground(context, width, height) {
    const g = context.createLinearGradient(0, 0, width, height);
    g.addColorStop(0, "rgba(255,255,255,0.03)");
    g.addColorStop(1, "rgba(255,255,255,0.01)");
    context.fillStyle = g;
    context.fillRect(0, 0, width, height);
  }

  function readDegrees(input, fallback) {
    const value = Number.parseFloat(input.value);
    return Number.isFinite(value) ? value : fallback;
  }

  function deg(value) {
    return (value * Math.PI) / 180;
  }

  function dist(a, b) {
    const dx = a[0] - b[0];
    const dy = a[1] - b[1];
    const dz = a[2] - b[2];
    return Math.sqrt(dx * dx + dy * dy + dz * dz);
  }

  function edgeKey(a, b) {
    return a < b ? `${a}-${b}` : `${b}-${a}`;
  }

  function sub(a, b) {
    return [a[0] - b[0], a[1] - b[1], a[2] - b[2]];
  }

  function dot(a, b) {
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
  }

  function cross(a, b) {
    return [
      a[1] * b[2] - a[2] * b[1],
      a[2] * b[0] - a[0] * b[2],
      a[0] * b[1] - a[1] * b[0],
    ];
  }

  function mag(v) {
    return Math.sqrt(dot(v, v));
  }

  function scale(v, s) {
    return [v[0] * s, v[1] * s, v[2] * s];
  }

  function centroid(points) {
    const sum = points.reduce((acc, p) => [acc[0] + p[0], acc[1] + p[1], acc[2] + p[2]], [0, 0, 0]);
    return [sum[0] / points.length, sum[1] / points.length, sum[2] / points.length];
  }

  function zOnPlaneAtXY(points3, x, y) {
    const p0 = points3[0];
    const p1 = points3[1];
    const p2 = points3[2];
    const n = cross(sub(p1, p0), sub(p2, p0));
    if (Math.abs(n[2]) < 1e-9) {
      return -Infinity;
    }
    const d = dot(n, p0);
    return (d - n[0] * x - n[1] * y) / n[2];
  }

  function pointInConvexPolygon(p, poly) {
    let sign = 0;
    for (let i = 0; i < poly.length; i += 1) {
      const a = poly[i];
      const b = poly[(i + 1) % poly.length];
      const cross2 = (b[0] - a[0]) * (p[1] - a[1]) - (b[1] - a[1]) * (p[0] - a[0]);
      if (Math.abs(cross2) < 1e-7) {
        continue;
      }
      const s = Math.sign(cross2);
      if (sign === 0) {
        sign = s;
      } else if (s !== sign) {
        return false;
      }
    }
    return true;
  }

  function lerp(a, b, t) {
    return a + (b - a) * t;
  }

  function bounds2d(verts) {
    let minX = Infinity;
    let maxX = -Infinity;
    let minY = Infinity;
    let maxY = -Infinity;
    for (const [x, y] of verts) {
      if (x < minX) minX = x;
      if (x > maxX) maxX = x;
      if (y < minY) minY = y;
      if (y > maxY) maxY = y;
    }
    return { minX, maxX, minY, maxY };
  }

  function clamp(v, lo, hi) {
    return Math.max(lo, Math.min(hi, v));
  }
})();
