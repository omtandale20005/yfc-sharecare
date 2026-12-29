document.documentElement.classList.add('js-enabled');

document.addEventListener('DOMContentLoaded', () => {
  // Mobile Navigation Toggle
  const toggleBtn = document.querySelector('[data-nav-toggle]');
  const mobileMenu = document.querySelector('[data-mobile-menu]');

  if (toggleBtn && mobileMenu) {
    toggleBtn.addEventListener('click', () => {
      const isOpen = mobileMenu.classList.toggle('open');
      toggleBtn.setAttribute('aria-expanded', String(isOpen));
    });
  }

  // Dismissible Alert Messages
  document.querySelectorAll('[data-alert-close]').forEach((btn) => {
    btn.addEventListener('click', () => {
      const alert = btn.closest('.alert');
      if (alert) {
        alert.style.opacity = '0';
        alert.style.transform = 'translateY(-4px)';
        setTimeout(() => alert.remove(), 220);
      }
    });
  });

  // Live Image Upload Preview (Donate an Item)
  const imageInput = document.querySelector('input[type="file"][name="image"]');
  const previewBox = document.querySelector('[data-image-preview]');
  const previewImg = document.querySelector('[data-image-preview-img]');
  const previewMeta = document.querySelector('[data-image-preview-meta]');

  if (imageInput && previewBox && previewImg && previewMeta) {
    imageInput.addEventListener('change', () => {
      const file = imageInput.files && imageInput.files[0];
      if (!file) {
        previewBox.classList.remove('visible');
        return;
      }

      const maxBytes = 5 * 1024 * 1024;
      const sizeMB = (file.size / (1024 * 1024)).toFixed(2);
      const validTypes = ['image/jpeg', 'image/png', 'image/webp'];

      if (!validTypes.includes(file.type)) {
        previewMeta.textContent = 'Unsupported file type. Please choose a JPG, PNG, or WEBP image.';
        previewImg.removeAttribute('src');
        previewBox.classList.add('visible');
        return;
      }

      if (file.size > maxBytes) {
        previewMeta.textContent = `Selected file is ${sizeMB} MB. Maximum allowed size is 5 MB.`;
        previewImg.removeAttribute('src');
        previewBox.classList.add('visible');
        return;
      }

      const reader = new FileReader();
      reader.onload = (event) => {
        previewImg.src = event.target.result;
        previewMeta.textContent = `${file.name} (${sizeMB} MB) — ready to upload`;
        previewBox.classList.add('visible');
      };
      reader.readAsDataURL(file);
    });
  }

  // Subtle Scroll Reveal Animation
  const revealEls = document.querySelectorAll('.reveal');
  if ('IntersectionObserver' in window && revealEls.length > 0) {
    const observer = new IntersectionObserver(
      (entries, obs) => {
        entries.forEach((entry) => {
          if (entry.isIntersecting) {
            entry.target.classList.add('in-view');
            obs.unobserve(entry.target);
          }
        });
      },
      { threshold: 0.08, rootMargin: '0px 0px -24px 0px' }
    );
    revealEls.forEach((el) => observer.observe(el));
  } else {
    revealEls.forEach((el) => el.classList.add('in-view'));
  }
});

// ==========================================================================
// Phase 2: AI Image Recognition, Request Assistant & ShareCare Chat Widget
// ==========================================================================
document.addEventListener('DOMContentLoaded', () => {
  const getCookie = (name) => {
    const match = document.cookie.match(new RegExp(`(^|; )${name}=([^;]*)`));
    return match ? decodeURIComponent(match[2]) : '';
  };

  const getCsrfToken = (scope) => {
    const input = (scope && scope.querySelector('input[name="csrfmiddlewaretoken"]'))
      || document.querySelector('input[name="csrfmiddlewaretoken"]');
    return input ? input.value : getCookie('csrftoken');
  };

  // 1. AI Image Recognition & Description Generator (Donate an Item)
  const donateAiBox = document.querySelector('[data-ai-donate-box]');
  if (donateAiBox) {
    const aiUrl = donateAiBox.dataset.aiUrl;
    const form = donateAiBox.closest('form');
    const imageInput = form ? form.querySelector('input[name="image"]') : null;
    const langSelect = donateAiBox.querySelector('[data-ai-language]');
    const hintInput = donateAiBox.querySelector('[data-ai-hint]');
    const generateBtn = donateAiBox.querySelector('[data-ai-generate-btn]');
    const spinner = donateAiBox.querySelector('[data-ai-spinner]');
    const btnText = donateAiBox.querySelector('[data-ai-btn-text]');
    const statusBox = donateAiBox.querySelector('[data-ai-status]');
    const resultCard = donateAiBox.querySelector('[data-ai-result]');
    const applyBtn = donateAiBox.querySelector('[data-ai-apply-btn]');
    const dismissBtn = donateAiBox.querySelector('[data-ai-dismiss-btn]');

    let latestSuggestion = null;

    const showStatus = (text, kind = 'is-info') => {
      statusBox.textContent = text;
      statusBox.className = `ai-status ${kind}`;
      statusBox.hidden = false;
    };

    generateBtn.addEventListener('click', async () => {
      const file = imageInput && imageInput.files && imageInput.files[0];
      if (!file) {
        showStatus('Please select an item image first, then click "Generate Description with AI".', 'is-warning');
        return;
      }

      const payload = new FormData();
      payload.append('image', file);
      payload.append('language', langSelect ? langSelect.value : 'en');
      payload.append('hint', hintInput ? hintInput.value.trim() : '');

      generateBtn.disabled = true;
      spinner.hidden = false;
      btnText.textContent = 'Analyzing photo...';
      resultCard.hidden = true;
      showStatus('Analyzing your uploaded image...', 'is-info');

      try {
        const resp = await fetch(aiUrl, {
          method: 'POST',
          headers: { 'X-CSRFToken': getCsrfToken(form) },
          body: payload,
        });
        const data = await resp.json();

        if (!resp.ok || !data.ok) {
          showStatus(data.error || 'Could not analyze image right now. You can continue filling the form manually.', 'is-error');
          return;
        }

        latestSuggestion = data;
        const sourceBadge = donateAiBox.querySelector('[data-ai-source-badge]');
        const relBadge = donateAiBox.querySelector('[data-ai-relevance-badge]');
        sourceBadge.textContent = data.source === 'ai' ? 'AI Suggestion' : 'Starter Draft (Fallback)';
        relBadge.textContent = data.is_relevant ? 'Relevant Photo' : 'Please Check Photo';
        relBadge.className = `badge ${data.is_relevant ? 'badge-approved' : 'badge-pending'}`;

        donateAiBox.querySelector('[data-ai-relevance-note]').textContent = data.relevance_note || '';
        donateAiBox.querySelector('[data-ai-item-name]').textContent = data.identified_item || '';
        donateAiBox.querySelector('[data-ai-category-name]').textContent = data.category_name || '';
        donateAiBox.querySelector('[data-ai-qty]').textContent = String(data.approximate_quantity || 1);
        donateAiBox.querySelector('[data-ai-condition]').textContent = `${data.condition_display || 'Good'} (confirm)`;
        donateAiBox.querySelector('[data-ai-condition-note]').textContent = data.condition_note || '';
        donateAiBox.querySelector('[data-ai-title]').textContent = data.title || '';
        donateAiBox.querySelector('[data-ai-description]').textContent = data.description || '';
        donateAiBox.querySelector('[data-ai-keywords]').textContent = data.keywords || '';

        resultCard.hidden = false;
        if (data.source === 'fallback' && data.fallback_notice) {
          showStatus(data.fallback_notice, 'is-warning');
        } else {
          showStatus('Suggestions ready! Review carefully before applying and submitting.', 'is-info');
        }
      } catch (err) {
        showStatus('AI service could not be reached. Please fill in the donation details manually.', 'is-error');
      } finally {
        generateBtn.disabled = false;
        spinner.hidden = true;
        btnText.textContent = 'Generate Description with AI';
      }
    });

    applyBtn.addEventListener('click', () => {
      if (!latestSuggestion || !form) return;
      const titleEl = form.querySelector('[name="title"]');
      const descEl = form.querySelector('[name="description"]');
      const catEl = form.querySelector('[name="category"]');
      const condEl = form.querySelector('[name="condition"]');
      const qtyEl = form.querySelector('[name="quantity"]');
      const kwEl = form.querySelector('[name="keywords"]');
      const assistedEl = form.querySelector('[name="ai_assisted"]');

      if (titleEl && latestSuggestion.title) titleEl.value = latestSuggestion.title;
      if (descEl && latestSuggestion.description) descEl.value = latestSuggestion.description;
      if (catEl && latestSuggestion.category_id) catEl.value = String(latestSuggestion.category_id);
      if (condEl && latestSuggestion.suggested_condition) condEl.value = latestSuggestion.suggested_condition;
      if (qtyEl && latestSuggestion.approximate_quantity) qtyEl.value = String(latestSuggestion.approximate_quantity);
      if (kwEl && latestSuggestion.keywords) kwEl.value = latestSuggestion.keywords;
      if (assistedEl) assistedEl.value = 'on';

      showStatus('Suggestions applied to the form. Please review and edit anything before clicking Submit Donation.', 'is-info');
    });

    dismissBtn.addEventListener('click', () => {
      resultCard.hidden = true;
    });
  }

  // 2. AI Request Assistant (Request an Item)
  const reqAiBox = document.querySelector('[data-ai-request-box]');
  if (reqAiBox) {
    const aiUrl = reqAiBox.dataset.aiUrl;
    const reqForm = document.querySelector('[data-request-form]');
    const textInput = reqAiBox.querySelector('[data-ai-request-input]');
    const btn = reqAiBox.querySelector('[data-ai-request-btn]');
    const spinner = reqAiBox.querySelector('[data-ai-request-spinner]');
    const btnText = reqAiBox.querySelector('[data-ai-request-btn-text]');
    const statusBox = reqAiBox.querySelector('[data-ai-request-status]');
    const resultCard = reqAiBox.querySelector('[data-ai-request-result]');
    const applyBtn = reqAiBox.querySelector('[data-ai-req-apply]');
    const dismissBtn = reqAiBox.querySelector('[data-ai-req-dismiss]');

    let latestReqSuggestion = null;

    const showReqStatus = (text, kind = 'is-info') => {
      statusBox.textContent = text;
      statusBox.className = `ai-status ${kind}`;
      statusBox.hidden = false;
    };

    btn.addEventListener('click', async () => {
      const text = (textInput.value || '').trim();
      if (text.length < 8) {
        showReqStatus('Please write a short sentence describing the item you need.', 'is-warning');
        return;
      }

      btn.disabled = true;
      spinner.hidden = false;
      btnText.textContent = 'Preparing suggestion...';
      resultCard.hidden = true;

      try {
        const resp = await fetch(aiUrl, {
          method: 'POST',
          headers: {
            'Content-Type': 'application/json',
            'X-CSRFToken': getCsrfToken(reqForm),
          },
          body: JSON.stringify({ text }),
        });
        const data = await resp.json();

        if (!resp.ok || !data.ok) {
          showReqStatus(data.error || 'Could not generate suggestions right now. Please complete the form manually.', 'is-error');
          return;
        }

        latestReqSuggestion = data;
        reqAiBox.querySelector('[data-ai-req-source]').textContent = data.source === 'ai' ? 'AI Suggestion' : 'Starter Draft (Fallback)';
        reqAiBox.querySelector('[data-ai-req-title]').textContent = data.requested_item || '';
        reqAiBox.querySelector('[data-ai-req-category]').textContent = data.category_name || '';
        reqAiBox.querySelector('[data-ai-req-qty]').textContent = String(data.quantity_required || 1);
        reqAiBox.querySelector('[data-ai-req-reason]').textContent = data.reason || '';
        reqAiBox.querySelector('[data-ai-req-note]').textContent = data.note || '';
        resultCard.hidden = false;
        statusBox.hidden = true;
      } catch (err) {
        showReqStatus('Request assistant is temporarily unavailable. You can fill in the form manually.', 'is-error');
      } finally {
        btn.disabled = false;
        spinner.hidden = true;
        btnText.textContent = 'Help Structure My Request';
      }
    });

    applyBtn.addEventListener('click', () => {
      if (!latestReqSuggestion || !reqForm) return;
      const itemEl = reqForm.querySelector('[name="requested_item"]');
      const catEl = reqForm.querySelector('[name="category"]');
      const qtyEl = reqForm.querySelector('[name="quantity_required"]');
      const reasonEl = reqForm.querySelector('[name="reason"]');

      if (itemEl && latestReqSuggestion.requested_item) itemEl.value = latestReqSuggestion.requested_item;
      if (catEl && latestReqSuggestion.category_id) catEl.value = String(latestReqSuggestion.category_id);
      if (qtyEl && latestReqSuggestion.quantity_required) qtyEl.value = String(latestReqSuggestion.quantity_required);
      if (reasonEl && latestReqSuggestion.reason) reasonEl.value = latestReqSuggestion.reason;

      showReqStatus('Suggestions applied below. Please review and confirm before submitting your request.', 'is-info');
    });

    dismissBtn.addEventListener('click', () => {
      resultCard.hidden = true;
    });
  }

  // 3. ShareCare Assistant Floating Chat Widget
  const widget = document.querySelector('[data-assistant-widget]');
  if (widget) {
    const chatUrl = widget.dataset.chatUrl;
    const toggleBtn = widget.querySelector('[data-assistant-toggle]');
    const closeBtn = widget.querySelector('[data-assistant-close]');
    const panel = widget.querySelector('[data-assistant-panel]');
    const messagesEl = widget.querySelector('[data-assistant-messages]');
    const chatForm = widget.querySelector('[data-assistant-form]');
    const inputEl = widget.querySelector('[data-assistant-input]');
    const sendBtn = widget.querySelector('[data-assistant-send]');

    const setOpen = (open) => {
      panel.hidden = !open;
      toggleBtn.setAttribute('aria-expanded', String(open));
      if (open) {
        inputEl.focus();
      }
    };

    const appendMsg = (text, who) => {
      const div = document.createElement('div');
      div.className = `assistant-msg ${who === 'user' ? 'assistant-msg-user' : 'assistant-msg-bot'}`;
      div.textContent = text;
      messagesEl.appendChild(div);
      messagesEl.scrollTop = messagesEl.scrollHeight;
      return div;
    };

    const sendQuestion = async (rawText) => {
      const message = (rawText || '').trim();
      if (!message) return;

      appendMsg(message, 'user');
      inputEl.value = '';
      sendBtn.disabled = true;
      const thinkingEl = appendMsg('Thinking...', 'bot');

      try {
        const resp = await fetch(chatUrl, {
          method: 'POST',
          headers: {
            'Content-Type': 'application/json',
            'X-CSRFToken': getCsrfToken(chatForm),
          },
          body: JSON.stringify({ message }),
        });
        const data = await resp.json();
        if (!resp.ok || !data.ok) {
          thinkingEl.textContent = data.error || 'Sorry, I could not answer right now. Please try the Contact Us page.';
        } else {
          thinkingEl.textContent = data.reply;
        }
      } catch (err) {
        thinkingEl.textContent = 'Connection error. Please visit How It Works or Contact Us for assistance.';
      } finally {
        sendBtn.disabled = false;
        messagesEl.scrollTop = messagesEl.scrollHeight;
      }
    };

    toggleBtn.addEventListener('click', () => setOpen(panel.hidden));
    closeBtn.addEventListener('click', () => setOpen(false));
    document.addEventListener('keydown', (e) => {
      if (e.key === 'Escape' && !panel.hidden) {
        setOpen(false);
        toggleBtn.focus();
      }
    });

    chatForm.addEventListener('submit', (e) => {
      e.preventDefault();
      sendQuestion(inputEl.value);
    });

    widget.querySelectorAll('[data-assistant-chip]').forEach((chip) => {
      chip.addEventListener('click', () => sendQuestion(chip.dataset.assistantChip));
    });
  }
});

// ==========================================================================
// Phase 3: Progressive Web App (Service Worker Registration)
// ==========================================================================
if ('serviceWorker' in navigator) {
  window.addEventListener('load', () => {
    navigator.serviceWorker.register('/sw.js', { scope: '/' }).catch(() => {
      // Service worker registration is optional when offline or over plain HTTP dev
    });
  });
}
