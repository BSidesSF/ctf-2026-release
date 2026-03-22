const questionButtons = document.querySelectorAll('.question-btn');
const statusMessage = document.getElementById('status-message');
const historyList = document.getElementById('history-list');
const historyEmpty = document.getElementById('history-empty');
const guessInput = document.getElementById('guess-input');
const guessButton = document.getElementById('guess-btn');
const questionCount = document.getElementById('question-count');
const characterList = document.getElementById('character-list');

function populateCharacterList(characters) {
    if (!characterList || !Array.isArray(characters)) {
        return;
    }
    characterList.innerHTML = '';
    const fragment = document.createDocumentFragment();
    characters.forEach((character) => {
        if (!character || !character.name) {
            return;
        }
        const option = document.createElement('option');
        option.value = character.name;
        if (character.show) {
            option.textContent = character.show;
        }
        fragment.appendChild(option);
    });
    characterList.appendChild(fragment);
}

window.loadCharacters = function (payload) {
    if (!payload) {
        return;
    }
    if (Array.isArray(payload)) {
        populateCharacterList(payload);
        return;
    }
    if (Array.isArray(payload.characters)) {
        populateCharacterList(payload.characters);
    }
};

function getQuestionMeta() {
    if (!questionCount) {
        return null;
    }
    return {
        count: Number(questionCount.dataset.count || 0),
        total: Number(questionCount.dataset.total || 0),
        limit: Number(questionCount.dataset.limit || 0),
    };
}

function updateQuestionMeta(newCount) {
    if (!questionCount) {
        return;
    }
    const total = Number(questionCount.dataset.total || 0);
    const limit = Number(questionCount.dataset.limit || 0);
    questionCount.dataset.count = String(newCount);
    questionCount.textContent = `Asked ${newCount} of ${total} (limit ${limit})`;
}

function disableAllQuestions() {
    questionButtons.forEach((button) => {
        button.disabled = true;
    });
}

function setStatus(message, level) {
    if (!statusMessage) {
        return;
    }
    const levelClass = level || 'info';
    statusMessage.classList.remove('hidden', 'alert-info', 'alert-success', 'alert-danger', 'alert-warning');
    statusMessage.classList.add(`alert-${levelClass}`);
    const strong = statusMessage.querySelector('strong');
    if (strong) {
        strong.textContent = message;
    } else {
        statusMessage.textContent = message;
    }
}

function addHistoryItem(questionText, answer) {
    if (!historyList) {
        return;
    }
    if (historyEmpty) {
        historyEmpty.classList.add('hidden');
    }
    const item = document.createElement('li');
    item.className = 'history-item';
    const questionSpan = document.createElement('span');
    questionSpan.className = 'history-question';
    questionSpan.textContent = questionText;
    const answerSpan = document.createElement('span');
    answerSpan.className = `history-answer ${answer ? 'answer-yes' : 'answer-no'}`;
    answerSpan.textContent = answer ? 'Yes' : 'No';
    item.appendChild(questionSpan);
    item.appendChild(answerSpan);
    historyList.appendChild(item);
}

function handleQuestionClick(event) {
    const button = event.currentTarget;
    const questionId = button.dataset.id;
    button.disabled = true;

    $.get(`/ask?question=${encodeURIComponent(questionId)}`, function (data) {
        if (data.reload) {
            window.location.reload();
            return;
        }
        if (data.error) {
            button.disabled = false;
            setStatus(data.error, 'danger');
            if (data.error.toLowerCase().includes('limit')) {
                disableAllQuestions();
            }
            return;
        }
        addHistoryItem(data.question_text, data.answer);
        const meta = getQuestionMeta();
        if (meta) {
            const newCount = meta.count + 1;
            updateQuestionMeta(newCount);
            if (meta.limit && newCount >= meta.limit) {
                disableAllQuestions();
                setStatus(`Question limit reached (${meta.limit}). Make your guess!`, 'warning');
            } else if (meta.limit) {
                const remaining = Math.max(meta.limit - newCount, 0);
                if (remaining === 1) {
                    setStatus('1 last question!', 'info');
                } else {
                    setStatus(`${remaining} questions to go`, 'info');
                }
            }
        } else {
            setStatus('Question recorded.', 'info');
        }
    }, 'json').fail(function () {
        button.disabled = false;
        setStatus('Unable to submit that question right now.', 'danger');
    });
}

function handleGuess() {
    if (!guessInput || !guessButton) {
        return;
    }
    const guessValue = guessInput.value.trim();
    if (!guessValue) {
        setStatus('Type a character name before guessing.', 'warning');
        return;
    }
    guessButton.disabled = true;

    $.get(`/guess?guess=${encodeURIComponent(guessValue)}`, function (data) {
        if (data.reload) {
            window.location.reload();
            return;
        }
        if (data.error) {
            guessButton.disabled = false;
            setStatus(data.error, 'danger');
            return;
        }
        setStatus('Guess submitted.', 'info');
    }, 'json').fail(function () {
        guessButton.disabled = false;
        setStatus('Unable to submit your guess right now.', 'danger');
    });
}

questionButtons.forEach((button) => {
    button.addEventListener('click', handleQuestionClick);
});

if (guessButton) {
    guessButton.addEventListener('click', handleGuess);
}
