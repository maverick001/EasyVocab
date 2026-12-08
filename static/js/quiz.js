/**
 * BKDict Quiz Application - Flashcard & Multiple Choice
 */

// Global state
let currentWord = null;
let currentMode = 'flashcard'; // 'flashcard' or 'quiz'
let quizChartInstance = null;
// Session length from the Settings page: 0 = no limit (the behaviour before it existed)
let sessionLimit = 0;
let sessionAnswered = 0;
// A multiple-choice question fetched ahead: the next one while the current one
// is answered, or, in flashcard mode, the first one for when the toggle is
// switched. {url, result} where result is a promise of {status, data}, or null
// if it failed
let prefetchedQuestion = null;

// DOM Elements
const quizLoading = document.getElementById('quizLoading');
const quizError = document.getElementById('quizError');
const quizErrorText = document.getElementById('quizErrorText');
const quizEmpty = document.getElementById('quizEmpty');
const quizSessionDone = document.getElementById('quizSessionDone');
const quizSessionDoneText = document.getElementById('quizSessionDoneText');
const newSessionBtn = document.getElementById('newSessionBtn');
const quizCard = document.getElementById('quizCard');
const categorySelect = document.getElementById('categorySelect');
const modeToggle = document.getElementById('modeToggle');
const quizFilterSelect = document.getElementById('quizFilterSelect');

// Card Elements
const wordDisplay = document.getElementById('wordDisplay');
const sentencesDisplay = document.getElementById('sentencesDisplay');
const translationDisplay = document.getElementById('translationDisplay');
const actionButtons = document.getElementById('actionButtons');

// Areas
const flashcardArea = document.getElementById('flashcardArea');
const quizArea = document.getElementById('quizArea');
const choicesContainer = document.getElementById('choicesContainer');
const feedbackArea = document.getElementById('feedbackArea');
const chartContainer = document.getElementById('chartContainer');
const quizImageContainer = document.getElementById('quizImageContainer');
const quizImage = document.getElementById('quizImage');
const quizIpaDisplay = document.getElementById('quizIpaDisplay');

// Buttons
const rememberBtn = document.getElementById('rememberBtn');
const notRememberBtn = document.getElementById('notRememberBtn');
const nextBtn = document.getElementById('nextBtn');
const retryBtn = document.getElementById('retryBtn');
const editWordBtn = document.getElementById('editWordBtn');

/**
 * Initialize quiz on page load
 */
document.addEventListener('DOMContentLoaded', async () => {
    // Initialize Theme. 'bkdict-theme' is the key the vocab page uses, so
    // dark mode is one setting shared by both pages.
    const savedTheme = localStorage.getItem('bkdict-theme') || 'light';
    if (savedTheme === 'dark') {
        document.body.classList.add('dark-mode');
    }

    // Theme Toggle
    const themeToggle = document.getElementById('themeToggle');
    if (themeToggle) {
        themeToggle.addEventListener('click', () => {
            document.body.classList.toggle('dark-mode');
            const newTheme = document.body.classList.contains('dark-mode') ? 'dark' : 'light';
            localStorage.setItem('bkdict-theme', newTheme);
            if (quizChartInstance) {
                quizChartInstance.options.scales.x.ticks.color = newTheme === 'dark' ? '#fff' : '#666';
                quizChartInstance.options.scales.y.ticks.color = newTheme === 'dark' ? '#fff' : '#666';
                quizChartInstance.update();
            }
        });
    }

    // Mode Toggle
    modeToggle.addEventListener('change', (e) => {
        currentMode = e.target.checked ? 'quiz' : 'flashcard';
        
        // Setup UI for mode
        if (currentMode === 'quiz') {
            flashcardArea.style.display = 'none';
            quizArea.style.display = 'block';
            chartContainer.style.display = 'block';
            loadQuizStats();
        } else {
            flashcardArea.style.display = 'block';
            quizArea.style.display = 'none';
            chartContainer.style.display = 'none';
        }

        // Reload word for new mode
        loadNextWord();
    });

    await loadCategories();
    await loadQuizPreferences();
    loadNextWord();

    // Event listeners
    rememberBtn.addEventListener('click', () => handleResult('remember'));
    notRememberBtn.addEventListener('click', () => handleResult('not_remember'));
    nextBtn.addEventListener('click', loadNextWord);
    retryBtn.addEventListener('click', loadNextWord);
    if (newSessionBtn) {
        newSessionBtn.addEventListener('click', () => {
            sessionAnswered = 0;
            loadNextWord();
        });
    }
    if (editWordBtn) {
        editWordBtn.addEventListener('click', () => {
            if (!currentWord) return;
            window.open(`/?word_id=${encodeURIComponent(currentWord.id)}`, '_blank', 'noopener');
        });
    }

    // Right arrow = "Next Word", only once the answer is revealed
    document.addEventListener('keydown', (e) => {
        if (e.key !== 'ArrowRight' || e.repeat) return;
        if (e.altKey || e.ctrlKey || e.metaKey || e.shiftKey) return;
        if (e.target.closest('select, input, textarea')) return;
        if (nextBtn.style.display === 'none') return;
        e.preventDefault();
        loadNextWord();
    });

    document.addEventListener('visibilitychange', dropQuestionFetchedAhead);

    // Category change listener
    categorySelect.addEventListener('change', () => {
        loadNextWord();
    });

    // Quiz Filter Dropdown
    if (quizFilterSelect) {
        quizFilterSelect.addEventListener('change', () => {
            loadNextWord();
        });
    }
});

/**
 * Load categories for dropdown
 */
async function loadCategories() {
    try {
        const response = await fetch('/api/categories');
        const data = await response.json();

        if (data.success && data.categories) {
            while (categorySelect.options.length > 1) {
                categorySelect.remove(1);
            }

            // Empty categories stay listed on the vocab page, but a quiz on
            // them has nothing to ask, so they are left out here.
            data.categories.filter(cat => cat.word_count > 0).forEach(cat => {
                const option = document.createElement('option');
                option.value = cat.name;
                option.textContent = `${cat.name} (${cat.word_count})`;
                categorySelect.appendChild(option);
            });
        }
    } catch (error) {
        console.error('Error loading categories:', error);
    }
}

/**
 * Read the quiz session length from the saved settings. Any failure leaves
 * it at 0 (no limit), so the quiz works exactly as before.
 */
async function loadQuizPreferences() {
    try {
        const response = await fetch('/api/settings');
        const data = await response.json();
        if (data.success && Number.isInteger(data.settings.quiz_session_size)) {
            sessionLimit = data.settings.quiz_session_size;
        }
    } catch (error) {
        console.error('Could not load quiz settings:', error);
    }
}

/**
 * Show the end-of-session card
 */
function showSessionDone() {
    quizLoading.style.display = 'none';
    quizError.style.display = 'none';
    quizEmpty.style.display = 'none';
    quizCard.style.display = 'none';
    quizSessionDoneText.textContent = `You reviewed ${sessionAnswered} words this session.`;
    quizSessionDone.style.display = 'block';
}

/** URL of the request for the next word, from the current category and filter and the given mode */
function nextWordUrl(mode = currentMode) {
    const category = categorySelect.value;
    const filter = quizFilterSelect ? quizFilterSelect.value : 'none';
    return `/api/quiz/next-word?category=${encodeURIComponent(category)}&mode=${mode}&filter=${filter}`;
}

/** Fetch one question: {status, data} */
async function fetchQuestion(url) {
    const response = await fetch(url);
    return { status: response.status, data: await response.json() };
}

/**
 * Multiple-choice mode: start fetching the next question now, while this one
 * is being answered, so Gemini writing its wrong options does not make the
 * next question wait. Not done in flashcard mode, where the next word depends
 * on how this one is answered, nor for the last question of a session.
 */
function prefetchNextQuestion(url) {
    if (currentMode !== 'quiz') return;
    if (sessionLimit > 0 && sessionAnswered + 1 >= sessionLimit) return;
    // A failed prefetch is not an error: the question is requested again on Next
    const result = fetchQuestion(url).catch(() => null);
    prefetchedQuestion = { url, result };
}

/**
 * Flashcard mode: fetch the first multiple-choice question for the current
 * category and filter in the background, so switching the toggle shows it at
 * once instead of waiting about a second for Gemini. Called on every flashcard
 * load; it fetches again only when the category or filter changed. Not done
 * once the session is finished.
 */
function prefetchToggleQuestion() {
    if (currentMode !== 'flashcard') return;
    if (sessionLimit > 0 && sessionAnswered >= sessionLimit) return;
    const url = nextWordUrl('quiz');
    if (prefetchedQuestion && prefetchedQuestion.url === url) return;
    // A failed prefetch is not an error: the question is requested again on the switch
    const result = fetchQuestion(url).catch(() => null);
    prefetchedQuestion = { url, result };
}

/**
 * Coming back to this tab (for example after Edit Word): a question fetched
 * ahead may show a meaning changed meanwhile, so it is dropped. In flashcard
 * mode a fresh one is fetched for the toggle; in multiple-choice mode the
 * next question is fetched again when Next is clicked.
 */
function dropQuestionFetchedAhead() {
    if (document.visibilityState !== 'visible' || !prefetchedQuestion) return;
    prefetchedQuestion = null;
    prefetchToggleQuestion();
}

/**
 * Load the next word for review
 */
async function loadNextWord() {
    try {
        if (sessionLimit > 0 && sessionAnswered >= sessionLimit) {
            showSessionDone();
            return;
        }
        showLoading();
        resetCard();

        const url = nextWordUrl();
        // Use the question fetched in the background while the last one was
        // being answered, if the category, filter and mode are unchanged.
        const early = prefetchedQuestion && prefetchedQuestion.url === url ? prefetchedQuestion.result : null;
        // A question for another URL is kept: in flashcard mode it is the one
        // waiting for the toggle, and a flashcard click must not throw it away.
        if (early) prefetchedQuestion = null;
        prefetchToggleQuestion();
        let result = early ? await early : null;
        // A prefetch that failed (network error, 500, 503 from Gemini) is not
        // shown as an error: ask again, as every Next click did before prefetching.
        if (!result || !(result.status === 404 || result.data.success)) {
            result = await fetchQuestion(url);
        }
        const { status, data } = result;

        if (status === 404) {
            showEmpty();
            return;
        }

        if (!data.success) {
            showError(data.error || 'Failed to load word');
            return;
        }

        currentWord = data.word;
        displayWord(currentWord);
        prefetchNextQuestion(url);

    } catch (error) {
        console.error('Error loading word:', error);
        showError('Network error. Please try again.');
    }
}

/**
 * Display the word on the card
 */
function displayWord(word) {
    quizLoading.style.display = 'none';
    quizError.style.display = 'none';
    quizEmpty.style.display = 'none';
    quizCard.style.display = 'flex';

    wordDisplay.textContent = word.word;

    // sentences
    if (word.example_sentence) {
        // One <p> per line, set as text: sentences are typed in or written by
        // Gemini, so they must never be parsed as HTML.
        sentencesDisplay.replaceChildren(...word.example_sentence.split('\n').map(sentence => {
            const p = document.createElement('p');
            p.textContent = sentence;
            return p;
        }));
    } else {
        sentencesDisplay.innerHTML = '<p><em>No example sentence available.</em></p>';
    }

    if (currentMode === 'flashcard') {
        translationDisplay.textContent = word.translation;
    } else {
        // Quiz Mode: Render Choices
        renderChoices(word.options);
    }
}

/**
 * Render Multiple Choice Options
 */
function renderChoices(options) {
    choicesContainer.innerHTML = '';
    
    if (!options || options.length === 0) {
        choicesContainer.innerHTML = '<p>Error: No options available.</p>';
        return;
    }

    options.forEach(optionText => {
        const btn = document.createElement('button');
        btn.className = 'quiz-choice-btn';
        btn.textContent = optionText;
        btn.onclick = () => handleChoiceSelection(btn, optionText);
        choicesContainer.appendChild(btn);
    });
}

/**
 * Handle Choice Selection (Quiz Mode)
 */
function handleChoiceSelection(btn, selectedText) {
    // Disable all buttons
    const allBtns = choicesContainer.querySelectorAll('button');
    allBtns.forEach(b => b.disabled = true);

    const isCorrect = selectedText === currentWord.translation;

    if (isCorrect) {
        btn.classList.add('correct');
        feedbackArea.textContent = "Correct! +1 Mark";
        feedbackArea.style.color = "#10b981";
        // Submit 'correct' result
        submitResult('correct');
    } else {
        btn.classList.add('incorrect');
        feedbackArea.textContent = `Incorrect. The correct answer is: ${currentWord.translation}`;
        feedbackArea.style.color = "#ef4444";
        
        // Highlight correct one
        allBtns.forEach(b => {
             if (b.textContent === currentWord.translation) {
                 b.classList.add('correct');
             }
        });
        
        // Submit 'incorrect' result (no score)
        submitResult('incorrect');
    }

    feedbackArea.style.display = 'block';
    nextBtn.style.display = 'block';
    nextBtn.focus();
    showWordImage();
    showIpa();
}

/**
 * Handle user result (Flashcard Mode)
 */
async function handleResult(result) {
    if (!currentWord) return;
    try {
        // Optimistic UI update: Show translation
        translationDisplay.style.display = 'block';
        actionButtons.style.display = 'none';
        nextBtn.style.display = 'block';
        nextBtn.focus();
        showWordImage();
        showIpa();

        await submitResult(result);

    } catch (error) {
        console.error('Error saving result:', error);
    }
}

/**
 * Submit result to API
 */
async function submitResult(result) {
    sessionAnswered++;
    try {
        const response = await fetch('/api/quiz/result', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
                word_id: currentWord.id,
                result: result,
                mode: currentMode
            })
        });
        
        const data = await response.json();
        if (!data.success) {
            console.error('Failed to save result:', data.error);
        } else if (currentMode === 'quiz' && result === 'correct') {
            // Update chart if we got a point
            loadQuizStats();
        }
    } catch (error) {
        console.error('Error submitting result:', error);
    }
}

/**
 * Reset card state for next word
 */
function resetCard() {
    translationDisplay.style.display = 'none';
    actionButtons.style.display = 'flex';
    nextBtn.style.display = 'none';
    feedbackArea.style.display = 'none';
    wordDisplay.textContent = '';
    sentencesDisplay.innerHTML = '';
    translationDisplay.textContent = '';
    choicesContainer.innerHTML = '';
    
    if (quizImageContainer) {
        quizImageContainer.style.display = 'none';
        quizImage.src = '';
    }

    if (quizIpaDisplay) {
        quizIpaDisplay.style.display = 'none';
        quizIpaDisplay.textContent = '';
    }
}

/**
 * Show word image if available
 */
function showWordImage() {
    if (currentWord && currentWord.image_file && quizImageContainer && quizImage) {
        quizImage.src = `/api/word-image/${encodeURIComponent(currentWord.image_file)}`;
        quizImageContainer.style.display = 'block';
        // Smooth scroll to the next button to ensure it and the image are visible
        nextBtn.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
    }
}

/**
 * Show IPA pronunciation if available for the current word
 */
function showIpa() {
    if (currentWord && currentWord.ipa && currentWord.ipa.trim() && quizIpaDisplay) {
        quizIpaDisplay.textContent = currentWord.ipa.trim();
        quizIpaDisplay.style.display = 'inline-block';
    }
}

/**
 * Show loading state
 */
function showLoading() {
    if (quizSessionDone) quizSessionDone.style.display = 'none';
    quizLoading.style.display = 'block';
    quizError.style.display = 'none';
    quizEmpty.style.display = 'none';
    quizCard.style.display = 'none';
}

/**
 * Show error state
 */
function showError(message) {
    quizLoading.style.display = 'none';
    quizError.style.display = 'block';
    quizEmpty.style.display = 'none';
    quizCard.style.display = 'none';
    quizErrorText.textContent = message;
}

/**
 * Show empty state (no more words)
 */
function showEmpty() {
    quizLoading.style.display = 'none';
    quizError.style.display = 'none';
    quizEmpty.style.display = 'block';
    quizCard.style.display = 'none';
}

/**
 * Load and Render Chart
 */
async function loadQuizStats() {
    try {
        const response = await fetch('/api/quiz/stats');
        const data = await response.json();
        
        if (data.success && data.stats) {
            renderChart(data.stats);
        }
    } catch (error) {
        console.error("Error loading stats", error);
    }
}

function renderChart(stats) {
    const ctx = document.getElementById('quizChart').getContext('2d');
    
    // Destroy previous instance if exists
    if (quizChartInstance) {
        quizChartInstance.destroy();
    }
    
    const labels = stats.map(s => s.date);
    const values = stats.map(s => s.score);

    // Detect theme
    const isDark = document.body.classList.contains('dark-mode');
    const textColor = isDark ? '#fff' : '#666';

    quizChartInstance = new Chart(ctx, {
        type: 'bar',
        data: {
            labels: labels,
            datasets: [{
                label: 'Daily Marks',
                data: values,
                backgroundColor: 'rgba(54, 162, 235, 0.6)',
                borderColor: 'rgba(54, 162, 235, 1)',
                borderWidth: 1
            }]
        },
        options: {
            responsive: true,
            scales: {
                y: {
                    beginAtZero: true,
                    ticks: { color: textColor, precision: 0 },
                    grid: { color: isDark ? 'rgba(255,255,255,0.1)' : 'rgba(0,0,0,0.1)' }
                },
                x: {
                    ticks: { color: textColor },
                    grid: { display: false }
                }
            },
            plugins: {
                legend: { labels: { color: textColor } }
            }
        }
    });
}
