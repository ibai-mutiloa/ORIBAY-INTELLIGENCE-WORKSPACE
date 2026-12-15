// Persistent, private chat history for the Oribay workspace.
(() => {
  const list = document.querySelector('#conversation-list');
  const newChatButton = document.querySelector('#new-chat');
  const refreshButton = document.querySelector('#history-refresh');
  const titleElement = document.querySelector('#chat-title');
  const introTemplate = document.querySelector('#intro')?.cloneNode(true);
  document.querySelector('#intro .prompts')?.setAttribute('hidden', '');
  const backdrop = document.querySelector('#sidebar-backdrop');
  const previewDialog = document.createElement('dialog');
  previewDialog.className = 'attachment-preview';
  document.body.append(previewDialog);
  previewDialog.addEventListener('click', event => { if (event.target === previewDialog) previewDialog.close(); });
  function attachmentCard(conversationId, attachmentId, name) {
    const button = make('button', 'attachment-card');
    button.type = 'button';
    button.append(make('span', 'attachment-card-icon', name.toLowerCase().endsWith('.pdf') ? 'PDF' : '▤'));
    const details = make('span', 'attachment-card-details');
    details.append(make('strong', '', name), make('small', '', 'Vista previa · Descargar'));
    button.append(details, make('span', 'attachment-card-arrow', '↗'));
    button.addEventListener('click', async () => {
      previewDialog.replaceChildren(make('p', 'notice', 'Cargando vista previa…'));
      previewDialog.showModal();
      const base = `/api/conversations/${encodeURIComponent(conversationId)}/attachments/${encodeURIComponent(attachmentId)}`;
      try {
        const data = await api(`${base}/preview`);
        const header = make('header', 'attachment-preview-header');
        const heading = make('div', '');
        heading.append(make('span', 'eyebrow', 'ARCHIVO DE ESTA CONVERSACIÓN'), make('h2', '', data.name));
        const close = make('button', 'attachment-preview-close', '×');
        close.type = 'button';
        close.setAttribute('aria-label', 'Cerrar vista previa');
        close.addEventListener('click', () => previewDialog.close());
        header.append(heading, close);
        const body = make('div', 'attachment-preview-body');
        if (data.pdf) {
          const frame = document.createElement('iframe');
          frame.title = `Vista previa de ${data.name}`;
          frame.src = `${base}?preview=1`;
          body.append(frame);
          const extract = document.createElement('details');
          extract.append(make('summary', '', 'Ver texto extraído que utiliza el asistente'),
                         make('pre', '', data.text));
          body.append(extract);
        } else {
          body.append(make('pre', 'attachment-preview-text', data.text));
        }
        const actions = make('div', 'attachment-preview-actions');
        const download = make('a', 'library-action', 'Descargar archivo');
        download.href = base;
        download.setAttribute('download', data.name);
        actions.append(download);
        if (data.pdf) {
          const open = make('a', 'library-action', 'Abrir PDF en otra pestaña');
          open.href = `${base}?preview=1`;
          open.target = '_blank';
          open.rel = 'noopener noreferrer';
          actions.append(open);
        }
        previewDialog.replaceChildren(header, body, actions);
      } catch (error) {
        previewDialog.replaceChildren(make('p', 'notice', error.message));
      }
    });
    return button;
  }
  let activeId = null;
  let activeTitle = '';
  let pendingFile = null;
  const summarizedIds = new Set();
  const summariesInFlight = new Set();
  let accessibleAgents = [];
  let agentCatalog = [];
  let agentMode = localStorage.getItem('oribay-agent-mode') === 'manual' ? 'manual' : 'auto';
  let lastManualAgent = localStorage.getItem('oribay-last-manual-agent') || '';
  function restoreManualAgent() {
    workspaceInput.value = agentMode === 'manual' && accessibleAgents.includes(lastManualAgent)
      ? `@${lastManualAgent} ` : '';
  }
  const mentionMenu = document.createElement('div');
  mentionMenu.className = 'agent-mention-menu';
  mentionMenu.setAttribute('role', 'group');
  mentionMenu.setAttribute('aria-label', 'Elegir agente');
  const composerFooter = document.querySelector('.composer footer');
  const fileInput = document.createElement('input');
  fileInput.type = 'file';
  fileInput.accept = '.pdf,.docx,.xlsx,.csv,.txt,.md,.markdown';
  fileInput.hidden = true;
  const attachButton = make('button', 'attach-button', '📎');
  attachButton.type = 'button';
  attachButton.setAttribute('aria-label', 'Adjuntar archivo');
  attachButton.title = 'Adjuntar PDF, Word, Excel, CSV o texto (máximo 10 MB)';
  const fileChip = make('div', 'file-chip');
  fileChip.hidden = true;
  attachButton.addEventListener('click', () => fileInput.click());
  fileInput.addEventListener('change', () => {
    pendingFile = fileInput.files?.[0] || null;
    fileChip.replaceChildren();
    if (pendingFile) {
      fileChip.append(make('span', '', `📎 ${pendingFile.name}`));
      const remove = make('button', '', '×');
      remove.type = 'button';
      remove.setAttribute('aria-label', 'Quitar archivo adjunto');
      remove.addEventListener('click', () => { pendingFile = null; fileInput.value = ''; fileChip.hidden = true; workspaceInput.required = true; });
      fileChip.append(remove);
      fileChip.hidden = false;
      workspaceInput.required = false;
      workspaceInput.focus();
    }
  });
  composerFooter?.before(fileInput, fileChip);
  composerFooter?.prepend(attachButton);
  composerFooter?.prepend(mentionMenu);
  function renderAgentMode() {
    composerFooter?.classList.toggle('manual-agent-mode', agentMode === 'manual');
    workspaceInput.placeholder = 'Pregunta a tus agentes o pide una acción…';
    mentionMenu.replaceChildren();
    const automatic = make('button', 'agent-mention-option', agentMode === 'auto' ? '✦ Automático activo' : '✦ Automático');
    automatic.type = 'button';
    automatic.setAttribute('aria-pressed', String(agentMode === 'auto'));
    automatic.addEventListener('click', event => {
      event.preventDefault();
      agentMode = 'auto';
      workspaceInput.value = workspaceInput.value.replace(/^\s*@[a-z][a-z0-9_-]*\s*/i, '');
      localStorage.setItem('oribay-agent-mode', agentMode);
      renderAgentMode();
      workspaceInput.focus();
    });
    mentionMenu.append(automatic);
    const selectedId = workspaceInput.value.match(/^\s*@([a-z][a-z0-9_-]*)(?:\s|$)/i)?.[1]?.toLowerCase();
    const selected = agentCatalog.find(item => item.id === selectedId && accessibleAgents.includes(item.id));
    if (selected && agentMode === 'manual') {
      const badge = make('span', 'agent-selected', `Agente: ${selected.name}`);
      const change = make('button', 'agent-change', 'Cambiar');
      change.type = 'button';
      change.addEventListener('click', () => {
        workspaceInput.value = workspaceInput.value.replace(/^\s*@[a-z0-9_-]+\s*/i, '');
        renderAgentMode();
        workspaceInput.focus();
      });
      mentionMenu.append(badge, change);
      return;
    }
    for (const item of agentCatalog.filter(item => accessibleAgents.includes(item.id))) {
      const button = make('button', 'agent-mention-option', item.name);
      button.type = 'button';
      button.addEventListener('click', () => {
        agentMode = 'manual';
        workspaceInput.value = `@${item.id} ${workspaceInput.value.replace(/^\s*@[a-z0-9_-]+\s*/i, '')}`;
        localStorage.setItem('oribay-agent-mode', agentMode);
        renderAgentMode();
        workspaceInput.focus();
      });
      mentionMenu.append(button);
    }
  }
  const chartLocale = { decimal: ',', thousands: '.', grouping: [3], currency: ['', ' €'] };

  function formattedAnswer(value) {
    const root = make('div', 'answer');
    const source = String(value || '').trim().replace(/\\([*`_])/g, '$1');
    const inline = (target, text) => {
      const marker = /\*\*([^*\n]+)\*\*|(?<!\*)\*([^*\n]+)\*(?!\*)|`([^`\n]+)`/g;
      let cursor = 0;
      for (const match of text.matchAll(marker)) {
        target.append(document.createTextNode(text.slice(cursor, match.index)));
        target.append(make(match[1] ? 'strong' : match[2] ? 'em' : 'code', '', match[1] || match[2] || match[3]));
        cursor = match.index + match[0].length;
      }
      target.append(document.createTextNode(text.slice(cursor)));
    };
    for (const block of source.split(/\n\s*\n/)) {
      if (!block.trim()) continue;
      let list = null;
      for (const line of block.split('\n')) {
        const heading = line.match(/^(#{1,3})\s+(.+)$/);
        const bullet = line.match(/^\s*[-*•]\s+(.+)$/);
        if (heading) {
          list = null;
          const element = make('h' + Math.min(heading[1].length + 1, 4), 'answer-heading');
          inline(element, heading[2]);
          root.append(element);
        } else if (bullet) {
          if (!list) { list = make('ul', 'answer-list'); root.append(list); }
          const element = make('li');
          inline(element, bullet[1]);
          list.append(element);
        } else {
          list = null;
          const element = make('p', 'answer-paragraph');
          inline(element, line);
          root.append(element);
        }
      }
    }
    return root;
  }

  async function api(url, options = {}) {
    const response = await fetch(url, {
      ...options,
      headers: { 'Content-Type': 'application/json', ...(options.headers || {}) },
    });
    const body = await response.json();
    if (!response.ok) throw new Error(body.error || 'No se pudo completar la acción.');
    return body;
  }

  function closeSidebar() {
    document.querySelector('.layout').classList.remove('sidebar-open');
  }

  function showWelcome() {
    const intro = introTemplate?.cloneNode(true);
    if (!intro) return;
    intro.querySelectorAll('[data-prompt]').forEach((button, index) => {
      const allowed = index === 1 ? accessibleAgents.includes('adhesiva')
        : accessibleAgents.includes('ventas') || (index === 2 || index === 4) && accessibleAgents.includes('adhesiva');
      button.hidden = !allowed;
      button.addEventListener('click', () => {
        workspaceInput.value = button.dataset.prompt;
        workspaceInput.focus();
      });
    });
    if (accessibleAgents.includes('expediciones')) {
      const button = make('button', '', '⇢  Consultar expediciones');
      button.type = 'button';
      button.addEventListener('click', () => {
        workspaceInput.value = `${agentMode === 'manual' ? '@expediciones ' : ''}Resume las expediciones pendientes de entrega`;
        workspaceInput.focus();
      });
      intro.querySelector('.prompts')?.append(button);
    }
    if (accessibleAgents.includes('desarrollos')) {
      const button = make('button', '', '◇  Consultar desarrollos');
      button.type = 'button';
      button.addEventListener('click', () => {
        workspaceInput.value = `${agentMode === 'manual' ? '@desarrollos ' : ''}Qué compatibilidades tiene la geometría 184?`;
        workspaceInput.focus();
      });
      intro.querySelector('.prompts')?.append(button);
    }
    intro.querySelector('.prompts')?.removeAttribute('hidden');
    if (!accessibleAgents.length) intro.querySelector('.prompts')?.append(make('p', 'notice', 'Conecta Google para consultar los agentes de datos disponibles para tu cuenta.'));
    workspaceChat.replaceChildren(intro);
  }

  async function refreshAgentPrompts() {
    let discoveryError = '';
    try {
      const data = await api('/api/agents/available');
      accessibleAgents = Array.isArray(data.agents) ? data.agents : [];
      agentCatalog = Array.isArray(data.catalog) ? data.catalog : [];
      discoveryError = data.error || '';
    } catch (error) { accessibleAgents = []; agentCatalog = []; discoveryError = error.message; }
    renderAgentMode();
    if (!activeId && !workspaceChat.hidden && workspaceChat.querySelector('#intro')) showWelcome();
    if (discoveryError) workspaceChat.querySelector('#intro .prompts')?.append(make('p', 'notice', discoveryError));
  }

  async function summarizeOnLeave() {
    if (!activeId) return;
    const id = activeId;
    if (summarizedIds.has(id) || summariesInFlight.has(id)) return;
    summariesInFlight.add(id);
    try {
      const result = await api(`/api/conversations/${encodeURIComponent(id)}/summary`, { method: 'POST', body: '{}' });
      if (result.summary) summarizedIds.add(id);
      await refreshHistory();
    } catch { /* A failed synopsis must not interrupt navigation. */ }
    finally { summariesInFlight.delete(id); }
  }

  function dateLabel(value) {
    if (!value) return '';
    const date = new Date(value);
    if (Number.isNaN(date.valueOf())) return '';
    return date.toLocaleDateString('es-ES', { day: 'numeric', month: 'short' });
  }

  function displayLabel(value) {
    const labels = {
      Mes: 'Mes', Fecha_Mes: 'Fecha', Unidades_Piezas: 'Unidades', Unidades: 'Unidades',
      Importe_Piezas_EUR: 'Facturación (€)', Facturacion_Piezas_EUR: 'Facturación (€)',
      Facturacion_EUR: 'Facturación (€)', Importe_EUR: 'Facturación (€)',
      Total_Facturado_EUR: 'Total facturado (€)', Tipo_Cargo: 'Concepto', Comercial: 'Comercial',
      Cliente: 'Cliente', Pais: 'País', Familia: 'Familia', Producto: 'Producto', Num_Mes: 'Mes'
    };
    const clean = String(value || '').replace(/\\_/g, '_').replace(/`/g, '').trim();
    return labels[clean] || clean.replace(/_/g, ' ');
  }

  function appendTable(host, raw) {
    const lines = String(raw || '').split(/\r?\n/).map(line => line.trim()).filter(line => line.includes('|'));
    const rows = lines.map(line => line.replace(/^\|/, '').replace(/\|$/, '').split(/(?<!\\)\|/).map(cell => cell.trim().replace(/\\\|/g, '|').replace(/\\_/g, '_').replace(/`/g, '')))
      .filter(row => row.some(Boolean) && !row.every(cell => /^:?-{2,}:?$/.test(cell.replace(/\s/g, ''))));
    if (rows.length < 2) { host.append(make('pre', 'table-raw', String(raw))); return; }

    const headers = rows[0];
    const normalized = headers.map(header => header.replace(/\s/g, '').toLowerCase());
    const amountNames = ['total_facturado_eur', 'facturacion_eur', 'importe_eur', 'facturacion_piezas_eur', 'importe_piezas_eur'];
    const amountIndex = amountNames.map(name => normalized.indexOf(name)).find(index => index >= 0);
    const unitIndex = normalized.findIndex(name => ['unidades_piezas', 'unidades'].includes(name));
    const monthIndex = normalized.findIndex(name => ['mes', 'fecha_mes', 'periodo'].includes(name));
    let indexes = headers.map((_, index) => index).filter(index => !/portes|freight|transport|^(mesnumero|mesnum|nummes|monthnumber|nombremes|monthname)$/i.test(normalized[index]));
    if (amountIndex !== undefined) {
      indexes = indexes.filter(index => !(/^(total_facturado_eur|facturacion_eur|importe_eur|facturacion_piezas_eur|importe_piezas_eur)$/.test(normalized[index]) && index !== amountIndex));
    }
    if (monthIndex >= 0 && unitIndex >= 0 && amountIndex !== undefined) indexes = [...new Set([monthIndex, unitIndex, amountIndex, ...indexes.filter(index => ![monthIndex, unitIndex].includes(index) && !/eur$/.test(normalized[index]))])];

    const table = make('table', 'data-table');
    const head = document.createElement('thead'), headRow = document.createElement('tr');
    indexes.forEach(index => { const cell = document.createElement('th'); cell.textContent = displayLabel(headers[index]); headRow.append(cell); });
    head.append(headRow); table.append(head);
    const body = document.createElement('tbody');
    function appendRows(start, count) {
    for (const row of rows.slice(start + 1, start + 1 + count)) {
      const tr = document.createElement('tr');
      indexes.forEach(index => {
        const td = document.createElement('td');
        let value = row[index] || '';
        const header = normalized[index].replace(/_/g, '');
        const isReferenceColumn = /(^|[^a-z])oem([^a-z]|$)|(^|[^a-z])oes([^a-z]|$)/i.test(normalized[index])
          || /^(referencia|ref|codigo|cod)(del)?cliente$/.test(header);
        if (isReferenceColumn && /^\d{1,3}(?:\.\d{3})+$/.test(value)) value = value.replace(/\./g, '');
        if (!isReferenceColumn && /^-?\d+(?:\.\d+)?$/.test(value) && !/^\d{4}-\d{2}(?:-\d{2})?$/.test(value)) {
          const number = Number(value);
          const isPercent = /pct|porcentaje|%/.test(normalized[index]);
          const isCount = /unidad|pieza|buena|producida|reoperar|horas?|totalperiodo/i.test(normalized[index])
            && !isPercent && !/eur|importe|facturaci[oó]n|precio|tarifa|coste|margen|€/.test(normalized[index]);
          const isMoney = !isPercent && !isCount && /eur|importe|facturaci[oó]n|precio|tarifa|coste|margen|€/.test(normalized[index]);
          value = new Intl.NumberFormat('es-ES', {
            minimumFractionDigits: isMoney ? 2 : 0,
            maximumFractionDigits: isMoney ? 2 : Number.isInteger(number) ? 0 : 2,
          }).format(number);
          if (isMoney) value += ' €';
          else if (isPercent) value += ' %';
        }
        td.textContent = value;
        tr.append(td);
      });
      body.append(tr);
    }
    }
    table.append(body);
    const wrap = make('div', 'data-table-wrap'); wrap.append(table);
    const total = rows.length - 1;
    const exportButton = make('button', 'table-export', 'Exportar a Google Sheets');
    exportButton.type = 'button';
    exportButton.addEventListener('click', async () => {
      exportButton.disabled = true;
      exportButton.textContent = 'Creando hoja…';
      try {
        const result = await sendJson('/api/tables/export-sheets', { table: raw });
        const link = make('a', 'table-export-link', 'Abrir en Google Sheets ↗');
        link.href = result.url; link.target = '_blank'; link.rel = 'noopener noreferrer';
        exportButton.replaceWith(link);
      } catch (error) { exportButton.disabled = false; exportButton.textContent = 'Exportar a Google Sheets'; alert(error.message); }
    });
    if (total <= 30) { appendRows(0, total); const actions = make('div', 'table-actions'); actions.append(exportButton); host.append(wrap, actions); return; }
    const details = make('details', 'data-table-details');
    details.append(make('summary', '', `Ver tabla de datos · ${total.toLocaleString('es-ES')} filas`), wrap);
    const more = make('button', 'table-more', 'Mostrar 25 filas más');
    more.type = 'button';
    let shown = 0;
    function reveal() {
      appendRows(shown, 25);
      shown = Math.min(total, shown + 25);
      more.hidden = shown >= total;
    }
    more.addEventListener('click', reveal);
    details.addEventListener('toggle', () => { if (details.open && !shown) reveal(); });
    details.append(more);
    host.append(details);
    const actions = make('div', 'table-actions'); actions.append(exportButton); host.append(actions);
  }

  async function renderChart(host, spec) {
    host.style.minHeight = '340px';
    const visual = spec?.mark || String(spec?.$schema || '').includes('vega-lite')
      ? { ...spec, width: Math.max(Number(spec.width) || 0, 620), height: Math.max(Number(spec.height) || 0, 300) }
      : spec;
    await vegaEmbed(host, visual, { actions: false, renderer: 'svg', formatLocale: chartLocale });
  }

  async function refreshHistory() {
    try {
      const data = await api('/api/conversations');
      list.replaceChildren();
      if (!data.items.length) {
        list.append(make('p', 'history-empty', 'Tus conversaciones aparecerán aquí.'));
        return;
      }
      for (const item of data.items) {
        if (item.summary) summarizedIds.add(item.id);
        const row = make('div', 'conversation-row' + (item.id === activeId ? ' active' : ''));
        const open = make('button', 'conversation-open');
        open.type = 'button';
        open.setAttribute('aria-label', `Abrir conversación: ${item.summary || item.title}`);
        const label = make('span', 'conversation-title', item.summary || item.title || 'Nueva conversación');
        const meta = make('span', 'conversation-meta', dateLabel(item.updated_at));
        open.append(label, meta);
        open.addEventListener('click', () => openConversation(item.id));
        const remove = make('button', 'conversation-delete', '×');
        remove.type = 'button';
        remove.title = 'Eliminar conversación';
        remove.setAttribute('aria-label', `Eliminar conversación: ${item.title}`);
        remove.addEventListener('click', async event => {
          event.stopPropagation();
          remove.disabled = true;
          try {
            await api(`/api/conversations/${encodeURIComponent(item.id)}`, { method: 'DELETE' });
            if (activeId === item.id) startNewChat();
            await refreshHistory();
          } catch (error) {
            remove.disabled = false;
            row.append(make('p', 'notice', error.message));
          }
        });
        row.append(open, remove);
        list.append(row);
      }
    } catch (error) {
      list.replaceChildren(make('p', 'history-empty', error.message));
    }
  }

  function startNewChat() {
    void summarizeOnLeave();
    pendingFile = null;
    fileInput.value = '';
    fileChip.hidden = true;
    workspaceInput.required = true;
    activeId = null;
    activeTitle = '';
    restoreManualAgent();
    renderAgentMode();
    titleElement.textContent = 'Nuevo chat';
    workspaceChat.hidden = false;
    libraryView.hidden = true;
    document.querySelector('.composer').hidden = false;
    document.querySelectorAll('nav [data-view]').forEach(item => item.classList.toggle('active', item.dataset.view === 'chat'));
    showWelcome();
    refreshHistory();
    closeSidebar();
    workspaceInput.focus();
  }

  function makeAssistantCard(message) {
    const card = make('article', 'msg bot');
    card.append(make('div', 'eyebrow', 'ORIBAY · ASISTENTE'));
    const routeNames = { ventas: 'Ventas', adhesiva: 'Aplicación Adhesiva', expediciones: 'Expediciones', desarrollos: 'Desarrollos', general: 'Fuera de los agentes', archivo: 'Archivo de la conversación', pdf: 'Informe', presentacion: 'Presentación', correo: 'Gmail · mensaje', drive: 'Google Drive', alerta: 'Alerta', error: 'Solicitud' };
    const trace = make('div', 'tool-run');
    if (message.steps?.length) {
      message.steps.forEach(item => stage(trace, '✦', item.name, item.detail || 'Paso completado', item.status === 'error' ? 'error' : 'done'));
    } else {
      stage(trace, '✦', 'Conversación', routeNames[message.route] || 'Respuesta guardada', 'done');
    }
    if (message.route === 'drive') stage(trace, serviceIcon('drive'), 'Google Drive', message.answer || 'Acción preparada', 'done');
    if (message.route === 'correo') stage(trace, serviceIcon('gmail'), 'Gmail', 'Borrador de correo', 'done');
    if (message.presentation?.url) stage(trace, serviceIcon('drive'), 'Google Slides', 'Presentación guardada en Drive', 'done');
    card.append(trace);
    if (message.answer) {
      if (accessibleAgents.includes(message.route) && !/^\s*#{1,3}\s/m.test(message.answer)) {
        card.append(make('h2', 'analysis-title', message.route === 'adhesiva' ? 'Análisis de producción' : message.route === 'ventas' ? 'Análisis de ventas' : message.route === 'expediciones' ? 'Análisis de expediciones' : message.route === 'desarrollos' ? 'Análisis de desarrollos' : 'Análisis de datos'));
      }
      card.append(formattedAnswer(message.answer));
    }
    if (message.email_invalid) card.append(make('p', 'notice', 'El borrador anterior se ha ocultado porque la consulta de ventas no obtuvo datos verificables. Vuelve a pedir el correo para generar uno nuevo.'));
    for (const spec of message.charts || []) {
      const chart = make('div', 'chart');
      if (spec.title) chart.setAttribute('aria-label', spec.title);
      card.append(chart);
      renderChart(chart, spec).catch(() => {
        chart.textContent = 'No se pudo mostrar este gráfico guardado.';
      });
    }
    for (const table of message.tables || []) appendTable(card, table);
    if (message.sql?.length) {
      const details = make('details');
      details.append(make('summary', '', 'Ver consultas SQL'), make('pre', '', message.sql.join('\n\n')));
      card.append(details);
    }
    if (message.email_snapshot?.body) {
      const mail = message.email_snapshot;
      card.append(make('pre', 'email', `Para: ${mail.to || '(destinatario)'}\nAsunto: ${mail.subject || ''}\n\n${mail.body}`));
    }
    if (message.document_library_id) {
      const documentLink = make('a', 'library-action', 'Descargar PDF guardado');
      documentLink.href = `/api/library/${encodeURIComponent(message.document_library_id)}/download`;
      documentLink.setAttribute('download', '');
      card.append(documentLink);
    }
    if (message.presentation?.url) {
      const slideLink = make('a', 'library-action', 'Abrir presentación editable');
      slideLink.href = message.presentation.url;
      slideLink.target = '_blank';
      slideLink.rel = 'noopener noreferrer';
      card.append(slideLink);
    }
    if (message.route === 'alerta' && message.plan) {
      const p = message.plan;
      card.append(make('div', 'rule', `Métrica: ${p.alert_metric || 'Pendiente'}\nCondición: ${p.alert_operator || ''} ${p.alert_threshold ?? 'Pendiente'}\nPeriodo: ${p.alert_period || 'Pendiente'}\nFrecuencia: ${p.alert_frequency || 'Pendiente'}`));
    }
    if (message.library_id) {
      const reveal = make('button', 'library-action', 'Cargando análisis guardado…');
      reveal.type = 'button';
      reveal.addEventListener('click', async () => {
        reveal.disabled = true;
        try {
          const saved = await getLibrary(`/api/library/${encodeURIComponent(message.library_id)}`);
          const payload = saved.payload || {};
          for (const spec of payload.charts || []) {
            const chart = make('div', 'chart');
            if (spec.title) chart.setAttribute('aria-label', spec.title);
            card.append(chart);
            try { await renderChart(chart, spec); }
            catch { chart.textContent = 'No se pudo mostrar este gráfico.'; }
          }
          for (const table of payload.tables || []) appendTable(card, table);
          reveal.remove();
        } catch (error) {
          reveal.disabled = false;
          reveal.textContent = 'No se pudo abrir el análisis guardado';
          card.append(make('p', 'notice', error.message));
        }
      });
      if (!message.charts?.length && !message.tables?.length) {
        reveal.textContent = 'Mostrar gráficos y datos';
        card.append(reveal);
      }
    }
    if (message.email_library_id) {
      const openEmail = make('button', 'library-action', 'Abrir borrador de correo');
      openEmail.type = 'button';
      openEmail.addEventListener('click', async () => {
        try {
          const saved = await getLibrary(`/api/library/${encodeURIComponent(message.email_library_id)}`);
          await showEmail(card, { ...saved.payload, library_id: saved.id });
          openEmail.remove();
        } catch (error) { card.append(make('p', 'notice', error.message)); }
      });
      card.append(openEmail);
    }
    return card;
  }

  async function openConversation(id) {
    try {
      if (activeId && activeId !== id) void summarizeOnLeave();
      pendingFile = null;
      fileInput.value = '';
      fileChip.hidden = true;
      workspaceInput.required = true;
      const data = await api(`/api/conversations/${encodeURIComponent(id)}`);
      activeId = data.id;
      activeTitle = data.title || 'Nuevo chat';
      const lastMention = [...(data.messages || [])].reverse().find(item => item.kind === 'user' && /^\s*@[a-z][a-z0-9_-]+\s/i.test(item.question || ''));
      const conversationAgent = lastMention?.question?.match(/^\s*@([a-z][a-z0-9_-]+)\s/i)?.[1]?.toLowerCase();
      workspaceInput.value = agentMode === 'manual' && accessibleAgents.includes(conversationAgent) ? `@${conversationAgent} ` : '';
      renderAgentMode();
      titleElement.textContent = activeTitle;
      workspaceChat.replaceChildren();
      let previousQuestion = '';
      for (const message of data.messages || []) {
        if (message.kind === 'user') {
          previousQuestion = message.question || '';
          const bubble = make('div', 'msg user', previousQuestion);
          if (message.attachment_id) {
            bubble.append(attachmentCard(id, message.attachment_id, message.attachment_name || 'Archivo adjunto'));
          }
          workspaceChat.append(bubble);
        } else {
          workspaceChat.append(makeAssistantCard(message));
          previousQuestion = '';
        }
      }
      workspaceChat.hidden = false;
      libraryView.hidden = true;
      document.querySelector('.composer').hidden = false;
      document.querySelectorAll('nav [data-view]').forEach(item => item.classList.toggle('active', item.dataset.view === 'chat'));
      await refreshHistory();
      closeSidebar();
      down();
    } catch (error) {
      workspaceChat.replaceChildren(make('p', 'notice', error.message));
    }
  }

  workspaceForm.onsubmit = async event => {
    event.preventDefault();
    const question = String(workspaceInput.value || '').trim() || (pendingFile ? 'Resume este archivo' : '');
    if (!question) return;
    if (agentMode === 'manual' && !pendingFile && !/^@[a-z][a-z0-9_-]+(?:\s|$)/i.test(question)) {
      workspaceInput.focus();
      workspaceInput.setCustomValidity('Elige un agente con @ antes de enviar.');
      workspaceInput.reportValidity();
      return;
    }
    workspaceInput.setCustomValidity('');
    const sentAgent = question.match(/^@([a-z][a-z0-9_-]+)\s/i)?.[1]?.toLowerCase();
    if (agentMode === 'manual' && accessibleAgents.includes(sentAgent)) {
      lastManualAgent = sentAgent;
      localStorage.setItem('oribay-last-manual-agent', sentAgent);
    }
    document.querySelector('#intro')?.remove();
    const selectedFile = pendingFile;
    const userBubble = make('div', 'msg user', question);
    if (selectedFile) userBubble.append(make('span', 'attachment-link', `📎 ${selectedFile.name}`));
    workspaceChat.append(userBubble);
    workspaceInput.value = '';
    workspaceSend.disabled = true;
    const card = make('article', 'msg bot');
    const run = make('div', 'tool-run');
    card.append(make('div', 'eyebrow', 'ORIBAY · ASISTENTE'), run);
    workspaceChat.append(card);
    const router = stage(run, '✦', 'Entendiendo la petición', 'Eligiendo entre los agentes y herramientas del espacio', 'running');
    down();
    try {
      if (!activeId) {
        const created = await api('/api/conversations', { method: 'POST', body: '{}' });
        activeId = created.id;
        activeTitle = question.slice(0, 72);
        titleElement.textContent = activeTitle;
      }
      let attachmentId = '';
      if (selectedFile) {
        if (selectedFile.size > 10 * 1024 * 1024) throw Error('El archivo no puede superar 10 MB.');
        setStage(router, 'running', `Leyendo ${selectedFile.name}…`);
        const formData = new FormData();
        formData.append('file', selectedFile);
        const uploaded = await fetch(`/api/conversations/${encodeURIComponent(activeId)}/attachments`, { method: 'POST', body: formData });
        const uploadResult = await uploaded.json();
        if (!uploaded.ok) throw Error(uploadResult.error || 'No se pudo adjuntar el archivo.');
        attachmentId = uploadResult.id;
        userBubble.querySelector('.attachment-link')?.replaceWith(
          attachmentCard(activeId, attachmentId, uploadResult.name));
      }
      await refreshHistory();
      const data = await sendJson('/api/ask', { question, conversation_id: activeId,
        agent_mode: selectedFile && !/^@/i.test(question) ? 'auto' : agentMode, attachment_id: attachmentId });
      if (selectedFile) { pendingFile = null; fileInput.value = ''; fileChip.hidden = true; workspaceInput.required = true; }
      run.replaceChildren();
      const stepIcons = { Router: '✦', Coordinador: '✧', Gemini: '✦', Archivo: '📎', Regla: '◷', Ventas: '▥', 'Ventas Oribay': '▥', 'Aplicación Adhesiva': '▥', Expediciones: '⇢', 'Logística - Expediciones': '⇢', Desarrollos: '◇', PDF: '▤', 'Google Slides': serviceIcon('drive'), Gmail: serviceIcon('gmail'), Drive: serviceIcon('drive') };
      const completedSteps = data.steps?.length ? data.steps : [{ name: 'Router', detail: `Ruta elegida: ${data.route}`, status: 'done' }];
      completedSteps.forEach((item, index) => {
        const row = stage(run, stepIcons[item.name] || '✦', item.name, item.detail || 'Paso completado', item.status === 'error' ? 'error' : 'done');
        row.style.animationDelay = `${index * 90}ms`;
      });
      if (data.answer) {
        if (accessibleAgents.includes(data.route) && !/^\s*#{1,3}\s/m.test(data.answer)) {
          card.append(make('h2', 'analysis-title', data.route === 'adhesiva' ? 'Análisis de producción' : data.route === 'ventas' ? 'Análisis de ventas' : data.route === 'expediciones' ? 'Análisis de expediciones' : data.route === 'desarrollos' ? 'Análisis de desarrollos' : 'Análisis de datos'));
        }
        card.append(formattedAnswer(data.answer));
      }
      if (data.route === 'alerta') showAlert(card, data.plan);
      for (const spec of data.charts || []) {
        const chart = make('div', 'chart');
        if (spec.title) chart.setAttribute('aria-label', spec.title);
        card.append(chart);
        try { await renderChart(chart, spec); }
        catch (error) { chart.textContent = 'No se pudo dibujar el gráfico: ' + error.message; }
      }
      for (const table of data.tables || []) appendTable(card, table);
      if (data.route === 'pdf') showPdf(card, data);
      if (data.route === 'presentacion' && data.presentation?.url) {
        const link = make('a', 'library-action primary-action', 'Abrir presentación editable');
        link.href = data.presentation.url;
        link.target = '_blank';
        link.rel = 'noopener noreferrer';
        card.append(link);
      }
      if (data.route === 'correo' && data.email) await showEmail(card, data.email);
      if (data.route === 'drive') await showDriveAction(card, data);
      if (data.sql?.length) {
        const details = make('details');
        details.append(make('summary', '', 'Ver consultas SQL'), make('pre', '', data.sql.join('\n\n')));
        card.append(details);
      }
      await refreshHistory();
      if (!workspaceInput.value && !selectedFile) restoreManualAgent();
      renderAgentMode();
    } catch (error) {
      if (selectedFile) workspaceInput.value = question;
      setStage(router, 'error', 'No se pudo completar la solicitud');
      card.append(make('p', 'notice', error.message));
      await refreshHistory();
    } finally {
      workspaceSend.disabled = false;
      down();
    }
  };

  workspaceInput.addEventListener('keydown', event => {
    if (event.key === 'Enter' && !event.shiftKey && !event.isComposing && !event.repeat) {
      event.preventDefault();
      if (!workspaceSend.disabled) {
        event.stopImmediatePropagation();
        if (String(workspaceInput.value || '').trim() || pendingFile) workspaceForm.requestSubmit();
      }
    }
  });
  workspaceInput.addEventListener('input', () => {
    workspaceInput.setCustomValidity('');
    const mentioned = workspaceInput.value.match(/^\s*@([a-z][a-z0-9_-]*)(?:\s|$)/i)?.[1]?.toLowerCase();
    if (mentioned && accessibleAgents.includes(mentioned)) agentMode = 'manual';
    renderAgentMode();
  });
  renderAgentMode();

  newChatButton.addEventListener('click', startNewChat);
  document.querySelector('nav [data-view="space"]')?.addEventListener('click', () => { void summarizeOnLeave(); });
  refreshButton.addEventListener('click', refreshHistory);
  document.querySelector('#sidebar-toggle')?.addEventListener('click', () => document.querySelector('.layout').classList.toggle('sidebar-open'));
  backdrop?.addEventListener('click', closeSidebar);
  refreshHistory();
  refreshAgentPrompts();
})();


