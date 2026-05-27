(function () {
  const STORAGE_KEY = 'elderly-companion-ui-language';
  const translations = {
    '/': {
      zh: {
        'title': 'Monitoring Dashboard',
        '.eyebrow': 'Phase 2 Monitoring Panel',
        'h1': 'Elderly Emotional Companion Monitoring Dashboard',
        '.hero-text': 'This page presents simulator data, semantic translation results, and health-related status interpretations in a structured way.',
        'a[href="/companion"]': 'Open companion chat',
        'a[href="/simulator-visualization"]': 'Open simulator console',
        'label[for="none"]': '',
      },
    },
    '/companion': {
      zh: {
        '.eyebrow': 'Companion Chat',
        'h1': 'Companion Chat Page',
        '.hero-text': 'This page shows sensor semantic states, proactive reminders, and user dialogue to help debug the overall companion workflow.',
        'a[href="/"]': 'Dashboard',
        'a[href="/simulator-visualization"]': 'Simulator Console',
        '.companion-sidebar article:nth-of-type(1) h2': 'Current Status Summary',
        '.companion-sidebar article:nth-of-type(2) h2': 'Assistant Status',
        '.companion-sidebar article:nth-of-type(3) h2': 'Proactive Reminder Policy',
        '.companion-sidebar article:nth-of-type(4) h2': 'Quick Messages',
        '#mark-read-button': 'Mark as Read',
        '#remind-later-button': 'Remind Me Later',
        '#save-policy-button': 'Save Policy',
        '.chat-header h2': 'Chat',
        '.chat-header .hint-text': 'This is a debug view; the chat layout is kept clean and clear.',
        '#reset-data-state-button': 'Reset Data State',
        '#clear-history-button': 'Clear History',
        '.composer-label': 'Message',
        '#companion-input': "Type a message here, e.g., I'm a bit nervous today.",
        '.companion-send-button': 'Send',
      },
    },
    '/simulator-visualization': {
      zh: {
        '.eyebrow': 'Simulator Console',
        'h1': 'Simulator Injection Console',
        '.hero-text': 'Manually adjust the full sensor payload, preview injected results in real time, and reproduce scenarios with one click using presets.',
        'a[href="/"]': 'Open Dashboard',
        'a[href="/companion"]': 'Open companion chat',
        '.simulator-controls-panel h2': 'Full Manual Tuning',
        '.simulator-presets-panel h2': 'Scenario Presets',
        '#simulator-preset-hint': "After selecting a preset, the sliders represent that scenario's center values. While the preset remains selected, each injection will randomly jitter numeric physiological values within a reasonable range.",
        '#apply-button': 'Apply Base Scenario',
        '#inject-once-button': 'Inject 1 Record',
        '#inject-ten-button': 'Inject 10 Records',
        '#start-auto-button': 'Start Auto Injection',
        '#stop-auto-button': 'Stop Auto Injection',
        '#reset-manual-button': 'Reset Manual Parameters',
        '#reset-button': 'Reset Simulator',
        '#demo-reset-button': 'Reset Demo Workspace',
        '#save-custom-preset-button': 'Save Current as Preset',
        '#preset-inject-once-button': 'Inject Current Preset Once',
        '#preset-inject-ten-button': 'Inject Current Preset 10x',
        '#preset-auto-button': 'Auto-run Current Preset',
      },
    },
  };

  function setText(selector, text) {
    const element = document.querySelector(selector);
    if (!element || !text) {
      return;
    }
    if (element.tagName === 'INPUT' || element.tagName === 'TEXTAREA') {
      element.placeholder = text;
      return;
    }
    element.textContent = text;
  }

  function applyLanguage(language) {
    const path = window.location.pathname;
    document.documentElement.lang = language === 'zh' ? 'zh-CN' : 'en';
    const currentTranslations = translations[path];
    if (!currentTranslations) {
      return;
    }

    if (language === 'en') {
      window.location.reload();
      return;
    }

    const zhMap = currentTranslations.zh || {};
    Object.entries(zhMap).forEach(([selector, text]) => {
      setText(selector, text);
    });
  }

  function updateButtonLabel(button, language) {
    button.textContent = language === 'zh' ? 'EN' : 'Chinese';
    button.title = language === 'zh' ? 'Switch to English' : 'Switch to Chinese';
  }

  function initLanguageToggle() {
    const button = document.createElement('button');
    button.type = 'button';
    button.className = 'language-toggle';
    document.body.appendChild(button);

    let language = localStorage.getItem(STORAGE_KEY) || 'en';
    updateButtonLabel(button, language);
    if (language === 'zh') {
      applyLanguage(language);
    }

    button.addEventListener('click', () => {
      language = language === 'zh' ? 'en' : 'zh';
      localStorage.setItem(STORAGE_KEY, language);
      updateButtonLabel(button, language);
      if (language === 'en') {
        window.location.reload();
      } else {
        applyLanguage(language);
      }
    });
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', initLanguageToggle);
  } else {
    initLanguageToggle();
  }
})();
