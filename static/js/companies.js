(() => {
  const cards = Array.from(document.querySelectorAll('[data-company-card]'));
  const search = document.querySelector('[data-company-search]');
  const filter = document.querySelector('[data-company-filter]');
  const count = document.querySelector('[data-company-count]');
  const empty = document.querySelector('[data-company-empty]');
  const comparePanel = document.querySelector('[data-company-compare-panel]');
  const compareStatus = document.querySelector('[data-compare-status]');
  const compareTable = document.querySelector('[data-company-comparison]');

  const addItems = (list, items, fallback) => {
    list.replaceChildren();
    const values = Array.isArray(items) && items.length ? items : [fallback];
    values.forEach((value) => {
      const item = document.createElement('li');
      item.textContent = value;
      list.append(item);
    });
  };

  const setCriteriaItems = (list, items, fallback) => {
    const column = list.closest('div');
    const hasItems = Array.isArray(items) && items.length > 0;
    column.hidden = !hasItems;
    if (hasItems) addItems(list, items, fallback);
    else list.replaceChildren();
    return hasItems;
  };

  const postJSON = async (url, payload) => {
    const response = await fetch(url, {
      method: 'POST',
      credentials: 'same-origin',
      headers: {'Content-Type': 'application/json'},
      body: JSON.stringify(payload)
    });
    const data = await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(data.error || `Request failed (${response.status}).`);
    return data;
  };

  const listText = (card, selector) => {
    const list = card.querySelector(selector);
    return list ? Array.from(list.querySelectorAll('li')).map((item) => item.textContent) : [];
  };

  const renderComparison = () => {
    const selected = cards.filter((card) => card.querySelector('[data-company-compare]').checked);
    comparePanel.hidden = selected.length === 0;
    compareTable.replaceChildren();
    if (!selected.length) return;
    if (selected.length < 2) {
      compareStatus.textContent = 'Select one more company to compare. You can compare up to three.';
      return;
    }

    compareStatus.textContent = `${selected.length} company examples selected. AI-found criteria appear after you check each official page.`;
    const table = document.createElement('table');
    const head = document.createElement('thead');
    const headerRow = document.createElement('tr');
    const compareHeading = document.createElement('th');
    compareHeading.scope = 'col';
    compareHeading.textContent = 'Compare';
    headerRow.append(compareHeading);
    selected.forEach((card) => {
      const heading = document.createElement('th');
      heading.scope = 'col';
      heading.textContent = card.dataset.company;
      headerRow.append(heading);
    });
    head.append(headerRow);
    table.append(head);

    const rows = [
      ['Role example', (card) => card.dataset.role],
      ['Role context (illustrative)', (card) => card.dataset.roleContext],
      ['Official criteria', (card) => {
        if (card.dataset.checked !== 'true') return 'Not checked yet.';
        return listText(card, '[data-official-criteria]').join(' · ') || 'No role-specific criteria stated.';
      }],
      ['Eligibility', (card) => {
        if (card.dataset.checked !== 'true') return 'Not checked yet.';
        return listText(card, '[data-eligibility-requirements]').join(' · ') || 'Not specified in source.';
      }],
      ['Technical skills', (card) => {
        if (card.dataset.checked !== 'true') return 'Not checked yet.';
        return listText(card, '[data-technical-skills]').join(' · ') || 'Not specified in source.';
      }],
      ['Assessment process', (card) => {
        if (card.dataset.checked !== 'true') return 'Not checked yet.';
        return listText(card, '[data-assessment-process]').join(' · ') || 'No assessment process stated.';
      }],
      ['Application steps', (card) => {
        if (card.dataset.checked !== 'true') return 'Not checked yet.';
        return listText(card, '[data-application-steps]').join(' · ') || 'Not specified in source.';
      }],
      ['Suggested practice', (card) => card.querySelector('[data-practice-note]').textContent || 'Not checked yet.']
    ];
    const body = document.createElement('tbody');
    rows.forEach(([label, valueForCard]) => {
      const row = document.createElement('tr');
      const title = document.createElement('th');
      title.scope = 'row';
      title.textContent = label;
      row.append(title);
      selected.forEach((card) => {
        const cell = document.createElement('td');
        cell.textContent = valueForCard(card);
        row.append(cell);
      });
      body.append(row);
    });
    const sourceRow = document.createElement('tr');
    const sourceTitle = document.createElement('th');
    sourceTitle.scope = 'row';
    sourceTitle.textContent = 'Official source';
    sourceRow.append(sourceTitle);
    selected.forEach((card) => {
      const cell = document.createElement('td');
      const link = card.querySelector('.company-source-link');
      if (link) {
        const source = document.createElement('a');
        source.href = link.href;
        source.target = '_blank';
        source.rel = 'noopener noreferrer';
        source.textContent = 'Open careers page ↗';
        cell.append(source);
      } else {
        cell.textContent = 'No source configured';
      }
      sourceRow.append(cell);
    });
    body.append(sourceRow);
    table.append(body);
    compareTable.append(table);
  };

  const updateCompanyFilter = () => {
    const query = search.value.trim().toLowerCase();
    const filterValue = filter.value;
    let visible = 0;
    cards.forEach((card) => {
      const searchable = `${card.dataset.company} ${card.dataset.role} ${card.dataset.roleContext}`.toLowerCase();
      const matchesQuery = searchable.includes(query);
      const matchesFilter = filterValue === 'all'
        || (filterValue === 'favorites' && card.dataset.favorite === 'true')
        || (filterValue === 'tracked' && card.dataset.tracked === 'true')
        || (filterValue === 'checked' && card.dataset.checked === 'true');
      card.hidden = !matchesQuery || !matchesFilter;
      if (!card.hidden) visible += 1;
    });
    count.textContent = `${visible} of ${cards.length} companies`;
    empty.hidden = visible !== 0;
  };

  cards.forEach((card) => {
    const checkButton = card.querySelector('[data-company-check]');
    const result = card.querySelector('[data-company-result]');
    const status = card.querySelector('[data-company-status]');

    checkButton.addEventListener('click', async () => {
      checkButton.disabled = true;
      result.hidden = false;
      const postingUrl = card.querySelector('[data-job-posting-url]').value.trim();
      status.textContent = postingUrl ? 'Reading the official job posting and analyzing it with AI...' : 'Creating general role preparation suggestions with AI...';

      try {
        const data = await postJSON(card.dataset.checkUrl, {posting_url: postingUrl});
        card.dataset.checked = 'true';
        const postingDetailsAvailable = data.job_details_available === true;
        const postingGuidance = card.querySelector('[data-posting-guidance]');
        postingGuidance.hidden = !postingUrl || postingDetailsAvailable;
        const generalMode = data.criteria_scope === 'general preparation suggestions';
        if (generalMode) {
          status.textContent = 'General role preparation suggestions are ready.';
        } else if (postingUrl && !postingDetailsAvailable) {
          status.textContent = 'The official page loaded, but its vacancy details were not readable.';
        } else {
          status.textContent = data.criteria_found
            ? 'Role-specific criteria found in the official source.'
            : 'This source did not state role-specific hiring criteria.';
        }
        card.querySelector('[data-company-summary]').textContent = data.summary;
        card.querySelector('[data-criteria-scope]').textContent = generalMode
          ? 'General AI preparation suggestions for this role. These are not verified company hiring requirements.'
          : postingDetailsAvailable
          ? 'Checked a specific job posting. Only requirements stated on that posting are shown below.'
          : postingUrl
            ? 'The supplied URL did not expose structured vacancy details; this result uses only the page text that was readable.'
            : 'Checked a general careers page. This is not a substitute for the requirements on a specific vacancy.';
        let hasCriteria = false;
        hasCriteria = setCriteriaItems(
          card.querySelector('[data-official-criteria]'),
          generalMode ? data.role_requirements : data.official_criteria,
          'No explicit role-specific requirements were stated in this source.'
        ) || hasCriteria;
        card.querySelector('[data-official-criteria]').closest('div').querySelector('h3').textContent = generalMode
          ? 'Role preparation focus'
          : 'Role-specific requirements';
        hasCriteria = setCriteriaItems(
          card.querySelector('[data-eligibility-requirements]'),
          data.eligibility_requirements,
          'Eligibility was not specified in this source.'
        ) || hasCriteria;
        hasCriteria = setCriteriaItems(
          card.querySelector('[data-technical-skills]'),
          data.technical_skills,
          'Technical skills were not specified in this source.'
        ) || hasCriteria;
        [['preferred_skills','preferred-skills'],['programming_languages','programming-languages'],['aptitude_topics','aptitude-topics'],['interview_topics','interview-topics']].forEach(([field,selector]) => {
          hasCriteria = setCriteriaItems(card.querySelector(`[data-${selector}]`), data[field], 'No suggestions available.') || hasCriteria;
        });
        hasCriteria = setCriteriaItems(
          card.querySelector('[data-experience-requirements]'),
          data.experience_requirements,
          'Experience requirements were not specified in this source.'
        ) || hasCriteria;
        hasCriteria = setCriteriaItems(
          card.querySelector('[data-location-work]'),
          data.location_and_work_arrangement,
          'Location or work arrangement was not specified in this source.'
        ) || hasCriteria;
        hasCriteria = setCriteriaItems(
          card.querySelector('[data-assessment-process]'),
          data.assessment_process,
          'Hiring assessments were not specified in this source.'
        ) || hasCriteria;
        hasCriteria = setCriteriaItems(
          card.querySelector('[data-application-steps]'),
          data.application_steps,
          'Application steps were not specified in this source.'
        ) || hasCriteria;
        card.querySelector('[data-criteria-sections]').hidden = !hasCriteria;
        card.querySelector('[data-no-criteria]').hidden = hasCriteria || generalMode;
        const relatedPrograms = data.related_program_information || [];
        const relatedProgramsSection = card.querySelector('[data-related-programs-section]');
        relatedProgramsSection.hidden = relatedPrograms.length === 0;
        if (relatedPrograms.length) {
          addItems(card.querySelector('[data-related-programs]'), relatedPrograms);
        }
        const practiceBasis = data.practice_topic_basis &&
          data.practice_topic_basis.toLowerCase() !== data.practice_topic.toLowerCase()
          ? ` (${data.practice_topic_basis})`
          : '';
        card.querySelector('[data-practice-note]').textContent = generalMode
          ? `General preparation topic: ${data.practice_topic}. AI-generated practice; not actual company interview questions.`
          : `Suggested topic: ${data.practice_topic}${practiceBasis}.`;

        const practiceLink = card.querySelector('[data-practice-link]');
        const skills = [...(data.technical_skills || []), ...(data.programming_languages || []), ...(data.interview_topics || [])].join(', ');
        const params = new URLSearchParams({topic:data.practice_topic,company:data.company,role:data.role,skills:skills.slice(0,400),mode:generalMode?'general':'job-specific'});
        practiceLink.href = `${card.dataset.practiceUrl}?${params}`;
        practiceLink.textContent = `Practice ${data.practice_topic} →`;
        practiceLink.hidden = false;
        const checkedSource = card.querySelector('[data-checked-source]');
        checkedSource.href = data.source_url;
        checkedSource.hidden = !data.source_url;
        card.querySelector('[data-checked-at]').textContent =
          `Source checked ${new Date(data.checked_at).toLocaleString()}.`;
        renderComparison();
        updateCompanyFilter();
      } catch (error) {
        status.textContent = error.message;
        if (postingUrl) card.querySelector('[data-posting-guidance]').hidden = false;
      } finally {
        checkButton.disabled = false;
      }
    });

    const favoriteButton = card.querySelector('[data-company-favorite]');
    favoriteButton.addEventListener('click', async () => {
      favoriteButton.disabled = true;
      try {
        const data = await postJSON(card.dataset.favoriteUrl, {});
        card.dataset.favorite = String(data.is_favorite);
        favoriteButton.setAttribute('aria-pressed', String(data.is_favorite));
        favoriteButton.textContent = data.is_favorite ? '★ Saved' : '☆ Save';
        updateCompanyFilter();
      } catch (error) {
        favoriteButton.textContent = error.message;
      } finally {
        favoriteButton.disabled = false;
      }
    });

    card.querySelector('[data-company-compare]').addEventListener('change', (event) => {
      const selected = cards.filter((item) => item.querySelector('[data-company-compare]').checked);
      if (selected.length > 3) {
        event.target.checked = false;
        compareStatus.textContent = 'Compare up to three companies at a time.';
      }
      renderComparison();
    });

    card.querySelectorAll('[data-checklist-item]').forEach((checkbox) => {
      checkbox.addEventListener('change', async () => {
        const previous = !checkbox.checked;
        checkbox.disabled = true;
        try {
          await postJSON(card.dataset.checklistUrl, {
            item_key: checkbox.dataset.checklistItem,
            completed: checkbox.checked
          });
          card.querySelector('[data-checklist-status]').textContent = 'Checklist saved.';
        } catch (error) {
          checkbox.checked = previous;
          card.querySelector('[data-checklist-status]').textContent = error.message;
        } finally {
          checkbox.disabled = false;
        }
      });
    });

    const analyzeButton = card.querySelector('[data-company-analyze]');
    const descriptionResult = card.querySelector('[data-description-result]');
    card.querySelector('[data-open-description]').addEventListener('click', () => {
      const descriptionPanel = card.querySelector('.company-feature-panel');
      descriptionPanel.open = true;
      descriptionPanel.scrollIntoView({behavior: 'smooth', block: 'center'});
      card.querySelector('[data-company-description]').focus();
    });
    analyzeButton.addEventListener('click', async () => {
      const description = card.querySelector('[data-company-description]').value;
      const profile = card.querySelector('[data-company-profile]').value;
      analyzeButton.disabled = true;
      descriptionResult.hidden = false;
      card.querySelector('[data-description-status]').textContent = 'Analyzing the job description...';
      try {
        const data = await postJSON(card.dataset.descriptionUrl, {description, profile});
        card.querySelector('[data-description-status]').textContent =
          `Analysis for ${data.company} · ${data.role}. This is based only on the text you provided.`;
        card.querySelector('[data-description-summary]').textContent = data.summary;
        card.querySelector('[data-description-profile-summary]').textContent = data.profile_summary;
        addItems(card.querySelector('[data-description-skills]'), data.required_skills, 'No explicit skills were listed.');
        addItems(card.querySelector('[data-description-qualifications]'), data.qualifications, 'No qualifications were listed.');
        addItems(card.querySelector('[data-description-responsibilities]'), data.responsibilities, 'No responsibilities were listed.');
        addItems(card.querySelector('[data-description-topics]'), data.interview_topics, 'No interview topics were identified.');
        addItems(card.querySelector('[data-description-matches]'), data.matching_requirements, 'No profile overlap identified.');
        addItems(card.querySelector('[data-description-gaps]'), data.requirements_to_explore, 'No additional requirements to explore.');
        card.querySelector('[data-description-keywords]').textContent = data.keywords.join(', ') || 'No keywords identified.';
        const practice = card.querySelector('[data-description-practice]');
        const skills = [...(data.required_skills || []), ...(data.interview_topics || [])].join(', ');
        const params = new URLSearchParams({topic:data.role,company:data.company,role:data.role,skills:skills.slice(0,400),mode:'job-specific'});
        practice.href = `${card.dataset.practiceUrl}?${params}`;
        practice.hidden = false;
      } catch (error) {
        card.querySelector('[data-description-status]').textContent = error.message;
      } finally {
        analyzeButton.disabled = false;
      }
    });
  });

  if (search && filter) {
    search.addEventListener('input', updateCompanyFilter);
    filter.addEventListener('change', updateCompanyFilter);
    updateCompanyFilter();
  }
  document.querySelector('[data-compare-clear]').addEventListener('click', () => {
    cards.forEach((card) => { card.querySelector('[data-company-compare]').checked = false; });
    renderComparison();
  });
})();
