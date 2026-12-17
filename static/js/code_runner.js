(() => {
  const form = document.querySelector('#ai-question-form');
  if (!form) return;

  const feedback = document.querySelector('#ai-question-feedback');
  const button = form.querySelector('button[type="submit"]');
  const question = document.querySelector('#generated-question');
  const languageValues = {
    Python: 'python',
    'C++': 'cpp',
    C: 'c',
    Java: 'java',
    JavaScript: 'javascript'
  };

  const setText = (selector, value) => {
    document.querySelector(selector).textContent = value || '';
  };

  const renderSamples = (samples) => {
    const container = document.querySelector('#generated-question-samples');
    container.replaceChildren();

    samples.forEach((sample, index) => {
      const article = document.createElement('article');
      article.className = 'code-runner-sample';
      const heading = document.createElement('h4');
      heading.textContent = `Example ${index + 1}`;
      const inputLabel = document.createElement('strong');
      inputLabel.textContent = 'Input';
      const input = document.createElement('pre');
      input.textContent = sample.input;
      const outputLabel = document.createElement('strong');
      outputLabel.textContent = 'Output';
      const output = document.createElement('pre');
      output.textContent = sample.output;
      const explanation = document.createElement('p');
      explanation.textContent = sample.explanation;
      article.append(heading, inputLabel, input, outputLabel, output, explanation);
      container.append(article);
    });
  };

  form.addEventListener('submit', async (event) => {
    event.preventDefault();
    button.disabled = true;
    feedback.textContent = 'Generating an AI question...';

    try {
      const response = await fetch('/api/coding-practice/generate', {
        method: 'POST',
        headers: {'Content-Type': 'application/json'},
        credentials: 'same-origin',
        body: JSON.stringify(Object.fromEntries(new FormData(form).entries()))
      });
      const data = await response.json().catch(() => ({}));
      if (!response.ok) {
        throw new Error(data.error || `Could not generate a question (${response.status}).`);
      }

      const problem = data.problem;
      setText('#generated-question-title', problem.title);
      setText('#generated-question-meta', `${problem.language} · ${problem.difficulty} · ${problem.topic}`);
      setText('#generated-question-description', problem.description);
      setText('#generated-input-format', problem.input_format);
      setText('#generated-output-format', problem.output_format);

      const constraints = document.querySelector('#generated-question-constraints');
      constraints.replaceChildren();
      problem.constraints.forEach((text) => {
        const item = document.createElement('li');
        item.textContent = text;
        constraints.append(item);
      });
      renderSamples(problem.samples);

      document.querySelector('#compiler-language').value = languageValues[problem.language] || 'python';
      document.querySelector('#compiler-code').value = problem.starter_code;
      if (problem.samples.length) {
        document.querySelector('#compiler-input').value = problem.samples[0].input;
        document.querySelector('#compiler-expected-output').value = problem.samples[0].output;
        document.querySelector('#check-expected-output').checked = true;
      }

      question.hidden = false;
      feedback.textContent = 'Question generated. Its first sample is loaded into the runner below.';
      question.scrollIntoView({behavior: 'smooth', block: 'start'});
    } catch (error) {
      feedback.textContent = error.message;
    } finally {
      button.disabled = false;
    }
  });
})();
