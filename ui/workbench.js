(function () {
  if (!element) return;
  var globalView = window.__crwWorkbenchView || (window.__crwWorkbenchView = {
    scale: null, x: 0, y: 0, focus: "overview", selected: null, vw: 0, sideOpen: false
  });

  function initRoot(root) {
    if (!root) return;
    var viewport = root.querySelector(".ow-viewport");
    var world = root.querySelector("[data-ow-world]");
    if (!viewport || !world) return;
    // Gradio 可能只更新子 DOM 而保留外层 root，也可能整体替换；两种情况都处理。
    if (root.__owReady && root.__owWorld === world && root.__owViewport === viewport) {
      if (root.__owApply) root.__owApply();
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

    root.querySelectorAll(".ow-node").forEach(function (card) {
      card.addEventListener("click", function (event) {
        event.stopPropagation();
        openDetail(card);
      });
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
      document.querySelectorAll(".ow-shell").forEach(function (root) {
        var world = root.querySelector("[data-ow-world]");
        if (!root.__owReady || root.__owWorld !== world) initRoot(root);
        else if (root.__owApply) root.__owApply();
      });
    }, 250);
  }
})();
