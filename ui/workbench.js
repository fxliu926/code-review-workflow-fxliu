(function () {
  if (!element) return;
  var globalState = window.__crwWorkbenchStatic || (window.__crwWorkbenchStatic = {
    selected: null, sideOpen: false
  });

  function initRoot(root) {
    if (!root) return;
    var viewport = root.querySelector(".ow-viewport");
    var world = root.querySelector("[data-ow-world]");
    if (!viewport || !world) return;

    if (root.__owReady && root.__owViewport === viewport) {
      if (root.__owWorld !== world) {
        root.__owWorld = world;
        root.__owFit();
      }
      return;
    }
    root.__owReady = true;
    root.__owViewport = viewport;
    root.__owWorld = world;
    if (globalState.sideOpen) root.classList.add("is-side-open");

    var worldW = Number(root.getAttribute("data-world-w")) || 900;
    var worldH = Number(root.getAttribute("data-world-h")) || 700;

    // 只做一次只读适配：把固定拓扑缩放到视口内，用户不能再移动节点或画布。
    function fit() {
      var vw = viewport.clientWidth;
      var vh = viewport.clientHeight;
      if (!vw || !vh) return false;
      var pad = 16;
      var scale = Math.min((vw - pad * 2) / worldW, (vh - pad * 2) / worldH, 1);
      scale = Math.max(0.36, Math.min(1, scale));
      var x = (vw - worldW * scale) / 2;
      var y = (vh - worldH * scale) / 2;
      world.style.transform = "translate(" + x.toFixed(2) + "px," +
        y.toFixed(2) + "px) scale(" + scale.toFixed(4) + ")";
      return true;
    }

    function openDetail(card) {
      var detail = root.querySelector("[data-ow-detail]");
      if (!detail) return;
      globalState.selected = card.getAttribute("data-step");
      root.querySelectorAll(".ow-node.is-selected").forEach(function (node) {
        node.classList.remove("is-selected");
      });
      card.classList.add("is-selected");
      var pairs = [
        ["[data-ow-detail-kind]", "data-kind"],
        ["[data-ow-detail-title]", "data-title"],
        ["[data-ow-detail-sub]", "data-sub"],
        ["[data-ow-detail-metric]", "data-metric"],
        ["[data-ow-detail-body]", "data-detail"]
      ];
      pairs.forEach(function (pair) {
        var target = detail.querySelector(pair[0]);
        if (target) target.textContent = card.getAttribute(pair[1]) || "";
      });
      detail.hidden = false;
    }

    function closeDetail() {
      var detail = root.querySelector("[data-ow-detail]");
      if (detail) detail.hidden = true;
      root.querySelectorAll(".ow-node.is-selected").forEach(function (node) {
        node.classList.remove("is-selected");
      });
      globalState.selected = null;
    }

    // 事件委托绑定在 root 上：Gradio 更新子节点后仍然有效，不会叠加监听器。
    root.addEventListener("click", function (event) {
      var card = event.target.closest(".ow-node");
      if (card && root.contains(card)) {
        event.stopPropagation();
        openDetail(card);
        return;
      }
      var action = event.target.closest("[data-ow-action]");
      if (action && root.contains(action)) {
        event.stopPropagation();
        var name = action.getAttribute("data-ow-action");
        if (name === "toggle-side") {
          globalState.sideOpen = !globalState.sideOpen;
          root.classList.toggle("is-side-open", globalState.sideOpen);
        } else if (name === "close-detail") {
          closeDetail();
        }
        return;
      }
      if (!event.target.closest(".ow-detail,.ow-side,.ow-side-tab,.ow-rail-side")) {
        closeDetail();
      }
    });

    root.__owFit = fit;
    root.__owOpenDetail = openDetail;
    if (!fit()) requestAnimationFrame(fit);

    if (globalState.selected) {
      var selected = root.querySelector('.ow-node[data-step="' + globalState.selected + '"]');
      if (selected) openDetail(selected);
      else globalState.selected = null;
    }
  }

  if (!window.__owStaticResizeBound) {
    window.__owStaticResizeBound = true;
    window.addEventListener("resize", function () {
      document.querySelectorAll(".ow-shell").forEach(function (root) {
        if (root.__owFit) root.__owFit();
      });
    });
  }

  var currentRoot = element.querySelector("[data-ow-root]");
  if (currentRoot) initRoot(currentRoot);

  // Gradio 流式更新只影响内容，静态布局始终重新适配且不引入拖拽状态。
  if (!window.__owStaticPoll) {
    window.__owStaticPoll = setInterval(function () {
      document.querySelectorAll(".ow-shell").forEach(function (root) {
        var world = root.querySelector("[data-ow-world]");
        if (!root.__owReady || root.__owWorld !== world) initRoot(root);
        else if (root.__owFit) root.__owFit();
        if (window.__crwWorkbenchStatic && window.__crwWorkbenchStatic.selected && root.__owOpenDetail) {
          var detail = root.querySelector("[data-ow-detail]");
          var card = root.querySelector('.ow-node[data-step="' + window.__crwWorkbenchStatic.selected + '"]');
          if (detail && detail.hidden && card) root.__owOpenDetail(card);
        }
      });
    }, 300);
  }
})();
