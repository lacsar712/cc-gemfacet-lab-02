/* 宝石切磨鉴证台 · roughs */
(function () {
  GF.bindPage({
    active: 'roughs',
    apiBase: '/api/roughs',
    preferredKeys: ['id', 'rough_no', 'stone_no', 'plan_no', 'grit', 'status', 'note'],
    formMap: {
      grit: (v) => Number(v),
    },
  });

  async function loadOpenBoard() {
    const host = document.getElementById('open-board');
    if (!host) return;
    try {
      const data = await GF.api('GET', '/api/roughs/open-board');
      const items = data.items || [];
      if (!items.length) { host.innerHTML = "<p class='muted'>暂无规划</p>"; return; }
      const rows = items.map((it) => {
        const lamp = it.openable
          ? "<span class='st-ok'>可开磨</span>"
          : "<span class='st-bad'>禁开磨</span>";
        const reasons = (it.reject_reasons || []).length
          ? it.reject_reasons.map((r) => `<span class="chip chip-bad">${GF.esc(r)}</span>`).join('')
          : "<span class='chip chip-ok'>口径通过</span>";
        const rail = it.active_rough_no ? GF.esc(it.active_rough_no) : '—';
        return `<tr><td>${GF.esc(it.plan_no)}</td><td>${GF.esc(it.stone_no)}</td>` +
          `<td><span class="${GF.STATUS_CLASS[it.plan_status] || ''}">${GF.esc(it.plan_status)}</span></td>` +
          `<td>${lamp}</td><td>${reasons}</td><td>${rail}</td></tr>`;
      }).join('');
      host.innerHTML = "<table class='data'><thead><tr><th>规划号</th><th>原石号</th><th>定档态</th>" +
        "<th>开磨灯</th><th>拒因芯片</th><th>占轨粗磨</th></tr></thead><tbody>" + rows + "</tbody></table>";
    } catch (ex) {
      host.innerHTML = `<p class='muted'>${GF.esc(ex.message || ex)}</p>`;
    }
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', loadOpenBoard);
  } else {
    loadOpenBoard();
  }
  document.getElementById('btn-refresh')?.addEventListener('click', loadOpenBoard);
})();
