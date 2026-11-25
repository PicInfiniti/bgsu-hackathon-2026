// Coach: Team & invites. Invite codes, which accounts are linked to which roster player,
// and what is shared with players (film and strategy boards, read-only for them).
const esc = (s = '') => String(s).replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const STATE = { open: 'Open', used: 'Used', revoked: 'Revoked', expired: 'Expired' };

/** "Whole team", "Jordan Ellis", "3 players" or "Not shared", for one share audience. */
export function audienceLabel(audience, names = {}) {
  if (!audience) return 'Not shared';
  if (audience === 'team') return 'Whole team';
  if (audience.length === 1) return names[audience[0]] || audience[0];
  return `${audience.length} players`;
}

export function mountTeamPage(el, { api, notify, players }) {
  const names = Object.fromEntries(players.map(p => [p.id, p.name]));
  const playerOptions = (selected = '') => `<option value="">Not linked</option>${players.map(p => `<option value="${esc(p.id)}" ${p.id === selected ? 'selected' : ''}>${esc(p.name)}${p.number != null ? ` #${esc(p.number)}` : ''}</option>`).join('')}`;
  let data = { invites: [], accounts: [], shares: { film: {}, strategy: {}, films: [], boards: [] } };

  function shareRow(kind, item) {
    const aud = data.shares[kind][item.id];
    const value = !aud ? 'none' : aud === 'team' ? 'team' : aud.length === 1 ? aud[0] : 'custom';
    return `<li><span><strong>${esc(item.title)}</strong>${item.date ? `<small>${esc(item.date)}</small>` : ''}</span>
      <label class="sr-only" for="share-${kind}-${esc(item.id)}">Share ${esc(item.title)} with</label>
      <select id="share-${kind}-${esc(item.id)}" data-share="${kind}" data-item="${esc(item.id)}">
        <option value="none" ${value === 'none' ? 'selected' : ''}>Not shared</option><option value="team" ${value === 'team' ? 'selected' : ''}>Whole team</option>
        ${value === 'custom' ? `<option value="custom" selected>${esc(audienceLabel(aud, names))}</option>` : ''}
        <optgroup label="One player">${players.map(p => `<option value="${esc(p.id)}" ${value === p.id ? 'selected' : ''}>${esc(p.name)}</option>`).join('')}</optgroup>
      </select></li>`;
  }

  function render() {
    const invites = data.invites;
    el.innerHTML = `<div class="team-page">
      <section class="panel team-card"><h3>Invite players</h3>
        <p class="muted">A player signs in the first time with their university email, a password they choose, and this code. Codes work once and expire after 14 days.</p>
        <div class="team-row"><label>For player<select data-invite-player>${playerOptions()}</select></label>
          <button type="button" class="primary compact" data-new-invite>Create invite code</button></div>
        <ul class="team-list">${invites.map(i => `<li><code>${esc(i.code)}</code><span>${esc(i.player_id ? names[i.player_id] || i.player_id : 'Any player · link after joining')}</span>
          <span class="team-state state-${i.state}">${STATE[i.state]}</span><small>until ${esc(i.expires_at.slice(0, 10))}</small>
          ${i.state === 'open' ? `<button type="button" class="text-button" data-revoke="${esc(i.code)}">Revoke</button>` : ''}</li>`).join('') || '<li class="muted">No invite codes yet.</li>'}</ul></section>
      <section class="panel team-card"><h3>Accounts</h3>
        <p class="muted">The role comes from the account. Players only see their own homework, their own notes, the team calendar, and what you share below.</p>
        <ul class="team-list">${data.accounts.map(a => `<li><span><strong>${esc(a.name || a.email)}</strong><small>${esc(a.email)}</small></span><span class="team-role role-${a.role}">${a.role === 'coach' ? 'Coach' : 'Player'}</span>
          ${a.role === 'player' ? `<label class="sr-only" for="link-${a.id}">Linked player</label><select id="link-${a.id}" data-link-account="${a.id}">${playerOptions(a.player_id)}</select>` : '<span></span>'}</li>`).join('')}</ul></section>
      <section class="panel team-card"><h3>Shared with players</h3>
        <p class="muted">Players can watch or view these, but not change them. Coach notes, health items and other players' records are never shared.</p>
        <h4>Film</h4><ul class="team-list share-list">${data.shares.films.map(f => shareRow('film', f)).join('') || '<li class="muted">No film yet.</li>'}</ul>
        <h4>Strategy boards</h4><ul class="team-list share-list">${data.shares.boards.map(b => shareRow('strategy', b)).join('') || '<li class="muted">No saved boards yet.</li>'}</ul></section>
    </div>`;
  }

  async function load() {
    try {
      const [invites, accounts, shares] = await Promise.all([api('/team/invites', undefined, 'GET'), api('/team/accounts', undefined, 'GET'), api('/team/shares', undefined, 'GET')]);
      data = { invites, accounts, shares }; render();
    } catch (error) { el.innerHTML = `<p class="muted">${esc(error.message)}</p>`; }
  }

  el.addEventListener('click', async e => {
    try {
      if (e.target.closest('[data-new-invite]')) {
        const invite = await api('/team/invites', { player_id: el.querySelector('[data-invite-player]').value || null });
        notify(`Invite code ${invite.code} created. Give it to the player in person or by message.`); await load();
      }
      const revoke = e.target.closest('[data-revoke]');
      if (revoke) { await api(`/team/invites/${encodeURIComponent(revoke.dataset.revoke)}/revoke`, {}); notify('Invite code revoked.'); await load(); }
    } catch (error) { notify(error.message, true); }
  });
  el.addEventListener('change', async e => {
    try {
      const link = e.target.closest('[data-link-account]');
      if (link) { data.accounts = await api(`/team/accounts/${link.dataset.linkAccount}`, { player_id: link.value || null }, 'PATCH'); notify('Account link saved.'); render(); }
      const share = e.target.closest('[data-share]');
      if (share && share.value !== 'custom') {
        const audience = share.value === 'none' ? 'none' : share.value === 'team' ? 'team' : [share.value];
        await api(`/team/shares/${share.dataset.share}/${encodeURIComponent(share.dataset.item)}`, { audience }, 'PUT');
        notify(audience === 'none' ? 'No longer shared.' : `Shared with ${audienceLabel(audience, names)}.`); await load();
      }
    } catch (error) { notify(error.message, true); await load(); }
  });
  return { show: load };
}
