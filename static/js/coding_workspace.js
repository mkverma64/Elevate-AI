(() => {
  const workspace = document.querySelector('#coding-workspace');
  if (!workspace || !window.CODING_PROBLEM) return;
  const problem = window.CODING_PROBLEM;
  const fallback = document.querySelector('#code-fallback');
  const editorHost = document.querySelector('#monaco-editor');
  const languageSelect = document.querySelector('#coding-language');
  const output = document.querySelector('#execution-output');
  const errorWrap = document.querySelector('#execution-error-wrap');
  const errorOutput = document.querySelector('#execution-error');
  const status = document.querySelector('#execution-status');
  const meta = document.querySelector('#execution-meta');
  const testResults = document.querySelector('#test-results');
  const feedback = document.querySelector('#run-feedback');
  const langNames = {Python: 'python', Java: 'java', C: 'c', 'C++': 'cpp', JavaScript: 'javascript'};
  let editor = null;
  let busy = false;

  const code = () => editor ? editor.getValue() : fallback.value;
  const setCode = (value) => editor ? editor.setValue(value) : (fallback.value = value);
  const syncTheme = () => {
    if (editor) monaco.editor.setTheme(document.documentElement.dataset.theme === 'dark' ? 'vs-dark' : 'vs');
  };

  const loadMonaco = () => {
    const formatButton = document.querySelector('#format-code');
    if (!window.require || !window.require.config) { formatButton.disabled = true; formatButton.title = 'Formatting requires Monaco Editor'; return; }
    window.require.config({paths: {vs: 'https://cdn.jsdelivr.net/npm/monaco-editor@0.52.2/min/vs'}});
    window.require(['vs/editor/editor.main'], () => {
      editorHost.hidden = false;
      fallback.hidden = true;
      editor = monaco.editor.create(editorHost, {
        value: fallback.value,
        language: langNames[languageSelect.value] || 'plaintext',
        theme: document.documentElement.dataset.theme === 'dark' ? 'vs-dark' : 'vs',
        automaticLayout: true,
        minimap: {enabled: false},
        lineNumbers: 'on',
        scrollBeyondLastLine: false,
        tabSize: 4,
        insertSpaces: true,
        fontSize: 14,
        fontFamily: 'Cascadia Code, Consolas, monospace',
        wordWrap: 'on',
        padding: {top: 16, bottom: 16},
        ariaLabel: 'Code editor'
      });
    }, () => { formatButton.disabled = true; formatButton.title = 'Formatting requires Monaco Editor'; });
  };
  loadMonaco();
  new MutationObserver(syncTheme).observe(document.documentElement, {attributes: true, attributeFilter: ['data-theme']});

  const divider = document.querySelector('.panel-divider');
  if (divider) {
    const resizeTo = (clientX) => {
      const bounds = workspace.getBoundingClientRect();
      const percent = Math.max(28, Math.min(64, ((clientX - bounds.left) / bounds.width) * 100));
      workspace.style.setProperty('--problem-width', `${percent}%`);
      if (editor) editor.layout();
    };
    divider.addEventListener('pointerdown', (event) => {
      event.preventDefault(); divider.classList.add('dragging'); divider.setPointerCapture(event.pointerId); resizeTo(event.clientX);
    });
    divider.addEventListener('pointermove', (event) => { if (divider.hasPointerCapture(event.pointerId)) resizeTo(event.clientX); });
    const stopResize = (event) => { divider.classList.remove('dragging'); if (divider.hasPointerCapture(event.pointerId)) divider.releasePointerCapture(event.pointerId); };
    divider.addEventListener('pointerup', stopResize);
    divider.addEventListener('pointercancel', stopResize);
    divider.addEventListener('keydown', (event) => {
      if (!['ArrowLeft', 'ArrowRight'].includes(event.key)) return;
      event.preventDefault();
      const current = workspace.getBoundingClientRect().width * (parseFloat(getComputedStyle(workspace).getPropertyValue('--problem-width')) || 43) / 100;
      resizeTo(workspace.getBoundingClientRect().left + current + (event.key === 'ArrowRight' ? 24 : -24));
    });
  }

  languageSelect.addEventListener('change', () => {
    if (editor) monaco.editor.setModelLanguage(editor.getModel(), langNames[languageSelect.value] || 'plaintext');
  });
  document.querySelector('#format-code').addEventListener('click', () => {
    const action = editor && editor.getAction('editor.action.formatDocument');
    if (action) action.run();
  });
  document.querySelector('#reset-code').addEventListener('click', () => {
    setCode(problem.starter_code || '');
    feedback.textContent = 'Starter code restored.';
  });
  document.querySelectorAll('.sample-input-button').forEach((button) => {
    button.addEventListener('click', () => {
      const sample = problem.samples[Number(button.dataset.sampleIndex)];
      if (sample) document.querySelector('#custom-input').value = sample.input;
    });
  });

  const showFailure = (message) => {
    status.textContent = 'Unavailable';
    status.className = 'status-badge status-error';
    output.textContent = message;
    errorWrap.hidden = true;
    meta.textContent = '';
    testResults.replaceChildren();
  };
  const makeRequest = async (url, body) => {
    const response = await fetch(url, {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(body), credentials: 'same-origin'});
    const data = await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(data.error || `Request failed (${response.status}).`);
    return data;
  };
  const setBusy = (next, label) => {
    busy = next;
    feedback.textContent = label || '';
    document.querySelectorAll('#run-code,#submit-code,[data-assist]').forEach((button) => {
      button.disabled = next || (workspace.dataset.runnerConfig !== 'true' && button.matches('#run-code,#submit-code'));
    });
  };

  document.querySelector('#run-code').addEventListener('click', async () => {
    if (busy) return;
    setBusy(true, 'Running code in the sandbox…');
    status.textContent = 'Running'; status.className = 'status-badge status-running';
    testResults.replaceChildren();
    try {
      const result = await makeRequest('/api/coding/run', {problem_id: problem.id, language: languageSelect.value, source_code: code(), stdin: document.querySelector('#custom-input').value});
      status.textContent = result.status; status.className = `status-badge ${result.status === 'Accepted' ? 'status-ok' : 'status-error'}`;
      output.textContent = result.stdout || '(No standard output)';
      const errors = [result.compile_output, result.stderr, result.message].filter(Boolean).join('\n');
      errorWrap.hidden = !errors;
      errorOutput.textContent = errors;
      meta.textContent = [result.time != null ? `Execution ${result.time}s` : '', result.memory != null ? `Memory ${result.memory} KB` : ''].filter(Boolean).join(' · ');
      feedback.textContent = 'Execution completed in the configured sandbox.';
    } catch (error) { showFailure(error.message); feedback.textContent = ''; }
    finally { setBusy(false, feedback.textContent); }
  });

  document.querySelector('#submit-code').addEventListener('click', async () => {
    if (busy) return;
    setBusy(true, 'Testing your solution, including private cases…');
    status.textContent = 'Checking'; status.className = 'status-badge status-running';
    output.textContent = 'Running the official test set…';
    errorWrap.hidden = true; testResults.replaceChildren();
    try {
      const result = await makeRequest('/api/coding/submit', {problem_id: problem.id, language: languageSelect.value, source_code: code()});
      status.textContent = result.status; status.className = `status-badge ${result.status === 'Accepted' ? 'status-ok' : 'status-error'}`;
      output.textContent = `${result.passed} of ${result.total} test cases passed.`;
      meta.textContent = [result.time != null ? `Total execution ${result.time}s` : '', result.memory != null ? `Peak memory ${result.memory} KB` : ''].filter(Boolean).join(' · ');
      result.cases.forEach((item) => {
        const row = document.createElement('div'); row.className = `test-result-row ${item.passed ? 'test-pass' : 'test-fail'}`;
        const name = document.createElement('strong'); name.textContent = item.case;
        const outcome = document.createElement('span'); outcome.textContent = item.status;
        row.append(name, outcome);
        if (item.kind === 'Sample' && item.stdout) { const stdout = document.createElement('pre'); stdout.textContent = item.stdout; row.append(stdout); }
        if (item.kind === 'Sample' && item.stderr) { const stderr = document.createElement('pre'); stderr.textContent = item.stderr; row.append(stderr); }
        testResults.append(row);
      });
      feedback.textContent = 'Results saved to your coding history.';
      window.setTimeout(() => window.location.reload(), 900);
    } catch (error) { showFailure(error.message); feedback.textContent = ''; }
    finally { setBusy(false, feedback.textContent); }
  });

  document.querySelectorAll('[data-assist]').forEach((button) => {
    button.addEventListener('click', async () => {
      if (busy) return;
      setBusy(true, 'Asking Gemini for learning guidance…');
      const answer = document.querySelector('#assist-answer'); answer.textContent = 'Preparing guidance…';
      try {
        const result = await makeRequest('/api/coding/assist', {problem_id: problem.id, action: button.dataset.assist, source_code: code()});
        answer.textContent = result.answer;
        feedback.textContent = 'AI guidance is separate from execution results.';
      } catch (error) { answer.textContent = error.message; feedback.textContent = ''; }
      finally { setBusy(false, feedback.textContent); }
    });
  });
})();
