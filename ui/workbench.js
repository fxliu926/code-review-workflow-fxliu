(function () {
  if (!element) return;
  var globalView = window.__crwWorkbenchView || (window.__crwWorkbenchView = {
    scale: null, x: 0, y: 0, focus: "overview", selected: null, vw: 0,
    sideOpen: false, nodePos: {}
  });
  if (!globalView.nodePos) globalView.nodePos = {};
  var LAYOUT_KEY = "crwWorkbenchLayout:v1";
  function readStoredLayout() {
    try {
      var embedded = document.documentElement.getAttribute("data-ow-layout");
      if (embedded) {
        var fromDom = JSON.parse(embedded);
        if (fromDom && typeof fromDom === "object" && Object.keys(fromDom).length) return fromDom;
      }
    } catch (e) {}
    try {
      var raw = window.localStorage.getItem(LAYOUT_KEY);
      if (!raw) return null;
      var data = JSON.parse(raw);
      return data && typeof data === "object" ? data : null;
    } catch (e) { return null; }
  }
  function persistLayout() {
    var raw = JSON.stringify(globalView.nodePos);
    renderLayoutCss();
    try { document.documentElement.setAttribute("data-ow-layout", raw); } catch (e) {}
    try { window.localStorage.setItem(LAYOUT_KEY, raw); } catch (e) {}
  }
  function clearStoredLayout() {
    renderLayoutCss();
    try { document.documentElement.removeAttribute("data-ow-layout"); } catch (e) {}
    try { window.localStorage.removeItem(LAYOUT_KEY); } catch (e) {}
  }
  function hydrateLayout() {
    var stored = readStoredLayout();
    if (stored && Object.keys(stored).length) globalView.nodePos = stored;
  }
  var layoutStyleEl = null;
  function renderLayoutCss() {
    if (!layoutStyleEl) {
      layoutStyleEl = document.getElementById("ow-custom-layout-style");
      if (!layoutStyleEl) {
        layoutStyleEl = document.createElement("style");
        layoutStyleEl.id = "ow-custom-layout-style";
        document.head.appendChild(layoutStyleEl);
      }
    }
    layoutStyleEl.textContent = Object.keys(globalView.nodePos).map(function (step) {
      var pos = globalView.nodePos[step];
      var safe = String(step).replace(/[^a-zA-Z0-9_-]/g, "");
      return '.ow-node[data-step="' + safe + '"]{left:' + pos.left + 'px !important;top:' + pos.top + 'px !important;}';
    }).join("\n");
  }
  hydrateLayout();
  renderLayoutCss();

  function initRoot(root) {
    if (!root) return;
    var viewport = root.querySelector(".ow-viewport");
    var world = root.querySelector("[data-ow-world]");
    if (!viewport || !world) return;
    // Gradio 可能只更新子 DOM 而保留外层 root，也可能整体替换；两种情况都处理。
    if (root.__owReady && root.__owWorld === world && root.__owViewport === viewport) {
      var firstNode = root.querySelector(".ow-node");
      if (root.__owFirstNode && firstNode && firstNode !== root.__owFirstNode && root.parentNode) {
        // Gradio 复用外层容器但替换了内部节点：克隆一份无旧监听器的 DOM 后重新绑定，
        // 避免旧节点引用把自定义位置 / 拖拽事件写到已脱离文档的元素上。
        var freshRoot = root.cloneNode(true);
        root.parentNode.replaceChild(freshRoot, root);
        initRoot(freshRoot);
        return;
      }
      if (root.__owApply) root.__owApply();
      if (globalView.nodePos && Object.keys(globalView.nodePos).length) {
        applySavedLayout();
      }
      if (globalView.selected) {
        var again = root.querySelector('.ow-node[data-step="' + globalView.selected + '"]');
        if (again && !again.classList.contains("is-selected")) openDetail(again);
      }
      return;
    }
    root.__owReady = true;
    root.__owWorld = world;
    root.__owViewport = viewport;

    var worldW = Number(root.getAttribute("data-world-w")) || 900;
    var worldH = Number(root.getAttribute("data-world-h")) || 700;
    var zoomLabel = root.querySelector("[data-ow-zoom]");
    var layoutStateEl = root.querySelector("[data-ow-layout-state]");
    var nodes = Array.prototype.slice.call(root.querySelectorAll(".ow-node"));
    root.__owFirstNode = nodes[0] || null;
    var edgeGroups = Array.prototype.slice.call(root.querySelectorAll(".ow-edge-group"));
    var initialEdges = edgeGroups.map(function (group) {
      var path = group.querySelector(".ow-edge");
      var label = group.querySelector(".ow-edge-label");
      return {
        group: group, path: path, label: label,
        d: path ? path.getAttribute("d") : "",
        lx: label ? label.getAttribute("x") : null,
        ly: label ? label.getAttribute("y") : null
      };
    });

    function nodeBox(card) {
      return {
        x: card.offsetLeft, y: card.offsetTop,
        w: card.offsetWidth, h: card.offsetHeight,
        cx: card.offsetLeft + card.offsetWidth / 2,
        cy: card.offsetTop + card.offsetHeight / 2
      };
    }

    // 用户拖动节点后，以当前几何位置重新布线；保留线的方向 / used / loop 语义。
    function dynamicRoute(src, tgt) {
      var dx = tgt.cx - src.cx;
      var dy = tgt.cy - src.cy;
      var x1, y1, x2, y2, c1x, c1y, c2x, c2y, labelX, labelY;
      if (Math.abs(dx) >= Math.abs(dy)) {
        if (dx >= 0) {
          x1 = src.x + src.w; y1 = src.cy; x2 = tgt.x; y2 = tgt.cy;
          var k = Math.max(30, Math.abs(dx) * 0.42);
          c1x = x1 + k; c1y = y1; c2x = x2 - k; c2y = y2;
          labelX = (x1 + x2) / 2; labelY = (y1 + y2) / 2 - 8;
        } else {
          var drop = Math.max(42, Math.abs(dy) * 0.35 + 28);
          x1 = src.cx; y1 = src.y + src.h; x2 = tgt.cx; y2 = tgt.y + tgt.h;
          c1x = x1; c1y = y1 + drop; c2x = x2; c2y = y2 + drop;
          labelX = (x1 + x2) / 2; labelY = Math.max(y1, y2) + drop * 0.78;
        }
      } else if (dy >= 0) {
        var down = Math.max(26, Math.abs(dy) * 0.42);
        x1 = src.cx; y1 = src.y + src.h; x2 = tgt.cx; y2 = tgt.y;
        c1x = x1; c1y = y1 + down; c2x = x2; c2y = y2 - down;
        labelX = (x1 + x2) / 2 + 6; labelY = (y1 + y2) / 2;
      } else {
        var lift = Math.max(42, Math.abs(dy) * 0.35 + 28);
        x1 = src.cx; y1 = src.y; x2 = tgt.cx; y2 = tgt.y;
        c1x = x1; c1y = y1 - lift; c2x = x2; c2y = y2 - lift;
        labelX = (x1 + x2) / 2; labelY = Math.min(y1, y2) - lift * 0.78;
      }
      return {
        d: "M " + x1.toFixed(1) + " " + y1.toFixed(1) +
           " C " + c1x.toFixed(1) + " " + c1y.toFixed(1) + ", " +
           c2x.toFixed(1) + " " + c2y.toFixed(1) + ", " +
           x2.toFixed(1) + " " + y2.toFixed(1),
        labelX: labelX, labelY: labelY
      };
    }

    function updateEdges() {
      edgeGroups.forEach(function (group) {
        var src = world.querySelector('.ow-node[data-step="' + group.getAttribute("data-src") + '"]');
        var tgt = world.querySelector('.ow-node[data-step="' + group.getAttribute("data-tgt") + '"]');
        if (!src || !tgt) return;
        var route = dynamicRoute(nodeBox(src), nodeBox(tgt));
        var path = group.querySelector(".ow-edge");
        var label = group.querySelector(".ow-edge-label");
        if (path) path.setAttribute("d", route.d);
        if (label) {
          label.setAttribute("x", route.labelX.toFixed(1));
          label.setAttribute("y", route.labelY.toFixed(1));
        }
      });
    }

    function restoreEdges() {
      initialEdges.forEach(function (item) {
        if (item.path) item.path.setAttribute("d", item.d);
        if (item.label) {
          if (item.lx !== null) item.label.setAttribute("x", item.lx);
          if (item.ly !== null) item.label.setAttribute("y", item.ly);
        }
      });
    }

    function applySavedLayout() {
      nodes.forEach(function (card) {
        var pos = globalView.nodePos[card.getAttribute("data-step")];
        if (pos) {
          card.style.left = pos.left + "px";
          card.style.top = pos.top + "px";
        }
      });
      if (Object.keys(globalView.nodePos).length) updateEdges();
      syncLayoutState();
    }

    function resetLayout() {
      globalView.nodePos = {};
      clearStoredLayout();
      nodes.forEach(function (card) {
        card.style.removeProperty("left");
        card.style.removeProperty("top");
      });
      restoreEdges();
      syncLayoutState();
    }

    function syncLayoutState() {
      if (!layoutStateEl) return;
      hydrateLayout();
      var custom = Object.keys(globalView.nodePos).length > 0;
      layoutStateEl.textContent = custom ? "自定义布局" : "默认布局";
      layoutStateEl.classList.toggle("is-custom", custom);
    }

    function apply() {
      world.style.transform = "translate(" + globalView.x.toFixed(2) + "px," +
        globalView.y.toFixed(2) + "px) scale(" + globalView.scale.toFixed(4) + ")";
      if (zoomLabel) zoomLabel.textContent = Math.round(globalView.scale * 100) + "%";
      syncRail();
    }

    function syncRail() {
      root.querySelectorAll("[data-ow-focus]").forEach(function (btn) {
        var focus = btn.getAttribute("data-ow-focus");
        var active = focus === globalView.focus ||
          (globalView.focus === "overview" && focus === "overview");
        btn.classList.toggle("is-active", active);
      });
    }

    function fit(silent) {
      var vw = viewport.clientWidth;
      var vh = viewport.clientHeight;
      if (!vw || !vh) return false;
      var pad = 16;
      var scale = Math.min((vw - pad * 2) / worldW, (vh - pad * 2) / worldH, 1);
      globalView.scale = Math.max(0.36, Math.min(1, scale));
      globalView.x = (vw - worldW * globalView.scale) / 2;
      globalView.y = (vh - worldH * globalView.scale) / 2;
      globalView.focus = "overview";
      globalView.vw = vw;
      apply();
      return true;
    }

    function setZoomAt(newScale, px, py) {
      var next = Math.max(0.36, Math.min(1.9, newScale));
      var wx = (px - globalView.x) / globalView.scale;
      var wy = (py - globalView.y) / globalView.scale;
      globalView.x = px - wx * next;
      globalView.y = py - wy * next;
      globalView.scale = next;
      if (globalView.focus !== "overview") globalView.focus = "custom";
      apply();
    }

    function zoomCenter(factor) {
      setZoomAt(globalView.scale * factor, viewport.clientWidth / 2, viewport.clientHeight / 2);
    }

    function focusStage(stageId) {
      var stage = root.querySelector('[data-stage="' + stageId + '"]');
      if (!stage) {
        fit();
        return;
      }
      var vw = viewport.clientWidth;
      var vh = viewport.clientHeight;
      var pad = 26;
      var w = stage.offsetWidth;
      var h = stage.offsetHeight;
      var scale = Math.min((vw - pad * 2) / w, (vh - pad * 2) / h, 1.18);
      scale = Math.max(0.55, Math.min(1.18, scale));
      globalView.scale = scale;
      globalView.x = (vw - w * scale) / 2 - stage.offsetLeft * scale;
      globalView.y = (vh - h * scale) / 2 - stage.offsetTop * scale;
      globalView.focus = stageId;
      apply();
    }

    function openDetail(card) {
      var detail = root.querySelector("[data-ow-detail]");
      if (!detail) return;
      globalView.selected = card.getAttribute("data-step");
      root.querySelectorAll(".ow-node.is-selected").forEach(function (n) {
        n.classList.remove("is-selected");
      });
      card.classList.add("is-selected");
      var fields = {
        kind: "[data-ow-detail-kind]",
        title: "[data-ow-detail-title]",
        sub: "[data-ow-detail-sub]",
        metric: "[data-ow-detail-metric]",
        body: "[data-ow-detail-body]"
      };
      var attrNames = {
        kind: "data-kind", title: "data-title", sub: "data-sub",
        metric: "data-metric", body: "data-detail"
      };
      Object.keys(fields).forEach(function (key) {
        var target = detail.querySelector(fields[key]);
        if (target) target.textContent = card.getAttribute(attrNames[key]) || "";
      });
      detail.hidden = false;
    }

    function closeDetail() {
      var detail = root.querySelector("[data-ow-detail]");
      if (detail) detail.hidden = true;
      root.querySelectorAll(".ow-node.is-selected").forEach(function (n) {
        n.classList.remove("is-selected");
      });
      globalView.selected = null;
    }

    nodes.forEach(function (card) {
      card.addEventListener("click", function (event) {
        event.stopPropagation();
        if (root.__owSuppressClick) {
          root.__owSuppressClick = false;
          event.preventDefault();
          return;
        }
        openDetail(card);
      });

      // 节点级拖拽：只移动被拖动的卡片，所有相连的边实时重算。
      var drag = null;
      card.addEventListener("pointerdown", function (event) {
        if (event.button !== 0 || event.ctrlKey || event.metaKey) return;
        root.__owSuppressClick = false;
        drag = {
          id: event.pointerId, px: event.clientX, py: event.clientY,
          left: card.offsetLeft, top: card.offsetTop, moved: false
        };
        if (card.setPointerCapture) card.setPointerCapture(event.pointerId);
      });
      card.addEventListener("pointermove", function (event) {
        if (!drag || drag.id !== event.pointerId) return;
        var dx = event.clientX - drag.px;
        var dy = event.clientY - drag.py;
        if (!drag.moved && Math.sqrt(dx * dx + dy * dy) < 4) return;
        if (!drag.moved) {
          drag.moved = true;
          card.classList.add("is-dragging");
          root.classList.add("is-node-dragging");
        }
        event.preventDefault();
        var nx = drag.left + dx / globalView.scale;
        var ny = drag.top + dy / globalView.scale;
        nx = Math.max(0, Math.min(worldW - card.offsetWidth, nx));
        ny = Math.max(0, Math.min(worldH - card.offsetHeight, ny));
        card.style.left = nx.toFixed(1) + "px";
        card.style.top = ny.toFixed(1) + "px";
        globalView.nodePos[card.getAttribute("data-step")] = {
          left: Number(nx.toFixed(1)), top: Number(ny.toFixed(1))
        };
        persistLayout();
        updateEdges();
        syncLayoutState();
      });
      function endDrag(event) {
        if (!drag || drag.id !== event.pointerId) return;
        if (drag.moved && event.type === "pointerup") {
          root.__owSuppressClick = true;
          setTimeout(function () { root.__owSuppressClick = false; }, 350);
        }
        drag = null;
        card.classList.remove("is-dragging");
        root.classList.remove("is-node-dragging");
        if (card.releasePointerCapture) {
          try { card.releasePointerCapture(event.pointerId); } catch (e) {}
        }
      }
      card.addEventListener("pointerup", endDrag);
      card.addEventListener("pointercancel", endDrag);
    });

    root.querySelectorAll("[data-ow-focus]").forEach(function (btn) {
      btn.addEventListener("click", function (event) {
        event.stopPropagation();
        var focus = btn.getAttribute("data-ow-focus");
        if (focus === "overview" || focus === "fit") fit();
        else focusStage(focus);
      });
    });

    root.querySelectorAll("[data-ow-action]").forEach(function (btn) {
      btn.addEventListener("click", function (event) {
        event.stopPropagation();
        var action = btn.getAttribute("data-ow-action");
        if (action === "zoom-in") zoomCenter(1.18);
        else if (action === "zoom-out") zoomCenter(0.84);
        else if (action === "fit") fit();
        else if (action === "actual") setZoomAt(1, viewport.clientWidth / 2, viewport.clientHeight / 2);
        else if (action === "reset-layout") resetLayout();
        else if (action === "close-detail") closeDetail();
        else if (action === "toggle-side") {
          globalView.sideOpen = !globalView.sideOpen;
          root.classList.toggle("is-side-open", globalView.sideOpen);
        }
        else if (action === "fullscreen") {
          if (document.fullscreenElement) {
            if (document.exitFullscreen) document.exitFullscreen();
          } else if (root.requestFullscreen) {
            root.requestFullscreen().catch(function () {});
          }
        }
      });
    });

    var pan = null;
    viewport.addEventListener("pointerdown", function (event) {
      if (event.button !== 0) return;
      if (event.target.closest(".ow-node,.ow-toolbar,.ow-detail,.ow-hint")) return;
      pan = { px: event.clientX, py: event.clientY, x: globalView.x, y: globalView.y };
      viewport.classList.add("is-panning");
      if (viewport.setPointerCapture) viewport.setPointerCapture(event.pointerId);
    });
    viewport.addEventListener("pointermove", function (event) {
      if (!pan) return;
      globalView.x = pan.x + (event.clientX - pan.px);
      globalView.y = pan.y + (event.clientY - pan.py);
      if (globalView.focus === "overview") globalView.focus = "custom";
      apply();
    });
    function endPan(event) {
      if (!pan) return;
      pan = null;
      viewport.classList.remove("is-panning");
      if (viewport.releasePointerCapture && event.pointerId !== undefined) {
        try { viewport.releasePointerCapture(event.pointerId); } catch (e) {}
      }
    }
    viewport.addEventListener("pointerup", endPan);
    viewport.addEventListener("pointercancel", endPan);

    viewport.addEventListener("wheel", function (event) {
      if (!(event.ctrlKey || event.metaKey)) return;
      event.preventDefault();
      var rect = viewport.getBoundingClientRect();
      var factor = event.deltaY < 0 ? 1.1 : 0.9;
      setZoomAt(globalView.scale * factor,
        event.clientX - rect.left, event.clientY - rect.top);
    }, { passive: false });

    viewport.addEventListener("click", function (event) {
      if (!event.target.closest(".ow-node,.ow-toolbar,.ow-detail")) closeDetail();
    });

    root.__owFit = function () { fit(); };
    root.__owApply = apply;
    if (globalView.sideOpen) root.classList.add("is-side-open");
    applySavedLayout();

    if (globalView.scale === null || !isFinite(globalView.scale) ||
        (globalView.focus === "overview" && globalView.vw &&
         Math.abs(viewport.clientWidth - globalView.vw) > 12)) {
      if (!fit()) requestAnimationFrame(function () { fit(); });
    } else {
      apply();
    }

    if (globalView.selected) {
      var selected = root.querySelector('.ow-node[data-step="' + globalView.selected + '"]');
      if (selected) openDetail(selected);
      else globalView.selected = null;
    }
  }

  if (!window.__owGlobalBound) {
    window.__owGlobalBound = true;
    window.addEventListener("resize", function () {
      document.querySelectorAll(".ow-shell").forEach(function (root) {
        if (!root.__owReady) return;
        if (window.__crwWorkbenchView && window.__crwWorkbenchView.focus === "overview") {
          if (root.__owFit) root.__owFit();
        } else if (root.__owApply) {
          root.__owApply();
        }
      });
    });
    document.addEventListener("fullscreenchange", function () {
      var root = document.querySelector(".ow-shell");
      if (root && root.__owFit) setTimeout(root.__owFit, 80);
    });
  }

  var currentRoot = element.querySelector("[data-ow-root]");
  if (currentRoot) initRoot(currentRoot);
  // Gradio 的流式更新可能复用或替换组件节点；用轻量轮询同步，避免依赖
  // 特定版本的 watch / MutationObserver 行为，也不会阻塞更新回调。
  if (!window.__owPoll) {
    window.__owPoll = setInterval(function () {
      hydrateLayout();
      document.querySelectorAll(".ow-shell").forEach(function (root) {
        var world = root.querySelector("[data-ow-world]");
        if (!root.__owReady || root.__owWorld !== world) initRoot(root);
        else if (root.__owApply) root.__owApply();
      });
    }, 250);
  }
})();
