import {api} from '../api.js';
import {pageTitle} from '../components/layout.js';
import {status} from '../components/status.js';
import {CATEGORIES} from '../enums.js';
import {dateTime, escape, station} from '../format.js';
import {formAction, showMessage} from '../forms.js';
import {store} from '../store.js';

function candidateTicket(hit, mayReturn) {
  const returnable = mayReturn;
  return `<div class="recall-ticket return-ticket">
    <div><strong class="mono">${escape(hit.seal_id)}</strong>
      <small>交付单 #${hit.claim_id} · ${escape(station(hit.pickup_station))}</small>
      <small>${escape(hit.category + ' · ' + hit.color)} · ${escape(hit.description)}</small></div>
    <div><progress aria-label="相似度" max="1" value="${hit.score}"></progress>
      <small>相似度 ${Math.round(hit.score * 100)}%</small>
      <small>同特征 ${hit.exact_features} · 碰撞桶 ${hit.collision_slots}</small></div>
    ${returnable ? '<form data-claim="' + hit.claim_id + '" data-seal="' + escape(hit.seal_id) + '">'
      + '<input name="original_mark" type="password" required placeholder="原暗记" minlength="3" aria-label="原封签暗记">'
      + '<input name="new_seal_id" required placeholder="新封签号" aria-label="新封签号">'
      + '<input name="new_mark" type="password" required placeholder="重录暗记" minlength="3" aria-label="新封签重录暗记">'
      + '<button type="submit" class="slim">核对并换签入柜</button></form>'
      : '<small>' + (mayReturn ? '' : '仅柜员办理退回') + '</small>'}
  </div>`;
}

function receiptBlock(receipt) {
  return `<div class="panel receipt"><h2>退件回执</h2><p><span class="stamp mono">${escape(receipt.code)}</span>
    ${status(receipt.bag_state)}</p><dl class="facts">
    <dt>新封签</dt><dd class="mono">${escape(receipt.new_seal_id)}</dd>
    <dt>原封签</dt><dd class="mono">${escape(receipt.original_seal_id)}</dd>
    <dt>原交付单</dt><dd>#${receipt.claim_id} · 取件站 ${escape(station(receipt.pickup_station))}</dd>
    <dt>拾获日</dt><dd>${escape(receipt.found_on)}</dd>
    <dt>退件站</dt><dd>${escape(station(receipt.returned_station))}</dd>
    <dt>办理时间</dt><dd>${escape(dateTime(receipt.returned_at))}</dd></dl>
    <p class="muted">原交付仍按旧封签留档；新封袋按原拾获日和退件描述供新线索查找。</p></div>`;
}

function receiptRow(item) {
  return '<tr><td class="mono">' + escape(item.code) + '</td><td class="mono">' + escape(item.new_seal_id)
    + '</td><td class="mono">' + escape(item.original_seal_id) + '</td><td>#' + item.claim_id
    + '</td><td>' + escape(item.found_on) + '</td><td>' + status(item.bag_state) + '</td></tr>';
}

export async function returns(main) {
  const mayReturn = store.user.role === 'clerk';
  main.innerHTML = pageTitle('RETURN / 退件', '退回换签与回柜',
    '旅客退回已领失物时封签可能已拆。按退件公开描述给未办退回的交付单排序，核对原暗记后换新封签入柜。')
    + `<div class="domain-grid search-grid"><div class="stack">
      <section class="panel"><h2>录入退件公开描述</h2>
        <p class="muted">描述仅用于比对原封袋外观，与私密暗记分开填写。</p>
        <div id="candidate-message"></div>
        ${mayReturn ? `<form id="candidate-form">
          <div class="fields"><label>类别<select name="category">${CATEGORIES.map(item => '<option>' + item + '</option>').join('')}</select></label>
            <label>主色<input name="color" maxlength="32" required placeholder="深蓝"></label></div>
          <label>退件公开描述<textarea name="description" required maxlength="160" placeholder="双肩包 黄色拉链 织布 背带"></textarea></label>
          <button type="submit">按描述排序交付单</button>
        </form>` : '<p class="empty">调度和稽核可查阅退件记录。</p>'}</section>
      <section class="panel"><h2>按新封签回查原交付单</h2>
        <div id="lookup-message"></div>
        <form id="lookup-form"><label>新封签号<input name="seal" required placeholder="BL-261123-031"></label>
          <button type="submit" class="slim">回查</button></form>
        <div id="lookup-result"></div></section>
      </div><section class="panel"><h2>未办退回的交付单</h2>
        <p class="muted">候选按退件公开描述相似度排序，核对原暗记才换签回柜。同一交付单最多一个新封签入柜。</p>
        <div id="candidate-results"><p class="empty">先录入退件公开描述取得排序。</p></div></section></div>
      <section class="panel"><h2>退件回柜记录</h2><div id="return-history"></div></section>`;
  const results = main.querySelector('#candidate-results');
  const message = main.querySelector('#candidate-message');
  const history = main.querySelector('#return-history');
  const lookupResult = main.querySelector('#lookup-result');
  const lookupMessage = main.querySelector('#lookup-message');

  async function refreshHistory() {
    const rows = await api.returns();
    history.innerHTML = rows.length ? '<div class="table-wrap"><table><thead><tr><th>退件单</th><th>新封签</th>'
      + '<th>原封签</th><th>原交付单</th><th>拾获日</th><th>新封袋</th></tr></thead><tbody>'
      + rows.map(receiptRow).join('') + '</tbody></table></div>'
      : '<p class="empty">还没有退件换签记录。</p>';
  }

  function bindCandidateForms(root) {
    root.querySelectorAll('form[data-claim]').forEach(form => formAction(form, message, async body => {
      const receipt = await api.returnItem({
        claim_id: Number(form.dataset.claim),
        new_seal_id: body.new_seal_id,
        original_mark: body.original_mark,
        new_mark: body.new_mark,
        // 新封袋沿用本次录入的退件公开描述。
        category: form.dataset.category || '包袋',
        color: form.dataset.color || '未注明',
        description: form.dataset.description || '退件换签',
      });
      await refreshHistory();
      lookupResult.innerHTML = receiptBlock(receipt);
      showMessage(message, '退件单 ' + receipt.code + ' 已换签 ' + receipt.new_seal_id + ' 入柜。');
    }));
  }

  const candidateForm = main.querySelector('#candidate-form');
  if (candidateForm) formAction(candidateForm, message, async body => {
    results.innerHTML = '<p class="empty">正在排序交付单…</p>';
    const rows = await api.returnCandidates(body);
    if (!rows.length) {
      results.innerHTML = '<p class="empty">没有未办退回的交付单可比较。</p>';
      return;
    }
    results.innerHTML = rows.map(hit => candidateTicket(hit, mayReturn)).join('');
    // 把本次录入的公开描述挂在表单上，退回时写入新封袋。
    results.querySelectorAll('form[data-claim]').forEach(form => {
      form.dataset.category = body.category;
      form.dataset.color = body.color;
      form.dataset.description = body.description;
    });
    bindCandidateForms(results);
  });

  main.querySelector('#lookup-form').addEventListener('submit', async event => {
    event.preventDefault();
    showMessage(lookupMessage, '');
    try {
      const receipt = await api.returnLookup(new FormData(event.currentTarget).get('seal'));
      lookupResult.innerHTML = receiptBlock(receipt);
    } catch (error) {
      lookupResult.innerHTML = '';
      showMessage(lookupMessage, error.message, 'error');
    }
  });

  await refreshHistory();
}
