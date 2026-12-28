"""
The Move button: which word is shown next, and the confirmation it gives.

Runs the real changeWordCategory() and navigateWord() in Node against a fake
page and server; skipped when Node is not installed.
"""
import json
import shutil
import subprocess

import pytest

from test_generate_ipa import js_function, read

HARNESS = """
const AppState = {
    currentCategory: 'CATEGORY', currentSortBy: 'SORT', currentIndex: INDEX, totalInCategory: 3,
    currentWord: { id: 1, word: 'consanguinity', category: 'old' }, isEditingTranslation: false,
};
const Elements = { changeCategorySelect: { value: 'new' }, categorySelect: { value: '' } };
let reply = { success: true, message: 'server message', merged: false };
let onRequest = () => {};
const loads = [], toasts = [], errors = [];
const console_ = console;
console = { log() {}, error() {} };
async function fetch() { onRequest(); return { json: async () => reply }; }
async function loadCategories() {}
function loadWord(category, index) { loads.push([category, index]); }
function showToast(message) { toasts.push(message); }
function showError(message) { errors.push(message); }
function incrementDailyCounter() {}
async function saveTranslation() {}
"""


def move(scenario='', category='old', sort='updated_at', index=0):
    """What the page loaded and said after one Move."""
    node = shutil.which('node')
    if not node:
        pytest.skip('node not installed')
    source = read('static', 'js', 'app.js')
    script = HARNESS.replace('CATEGORY', category).replace('SORT', sort).replace('INDEX', str(index))
    script += js_function(source, 'navigateWord') + js_function(source, 'changeWordCategory')
    script += f"""(async () => {{ {scenario}
        await changeWordCategory();
        console_.log(JSON.stringify({{ loads, toasts, errors }})); }})();"""
    result = subprocess.run([node, '-e', script], capture_output=True, text=True,
                            encoding='utf-8', timeout=30)
    assert result.returncode == 0, result.stderr
    return json.loads(result.stdout)


@pytest.mark.parametrize('index', [0, 1, 2])
def test_leaving_the_browsed_category_shows_the_word_that_took_its_place(index):
    """Same index, not the next one; for the last word the server clamps it"""
    assert move(index=index)['loads'] == [['old', index]]


@pytest.mark.parametrize('sort, shown', [
    ('updated_at', 2),      # the moved word jumps to the front
    ('review_count', 2),    # likewise
    ('updated_at_asc', 1),  # it goes to the end, so the next one slides back
])
def test_all_view_shows_the_next_word_in_every_sort(sort, shown):
    assert move(category='All', sort=sort, index=1)['loads'] == [['All', shown]]


def test_emptying_the_category_loads_nothing():
    """loadCategories() has already gone back to the welcome screen"""
    state = move("loadCategories = async () => { AppState.currentCategory = null; };")
    assert state['loads'] == []


def test_a_move_says_which_word_went_where():
    state = move("onRequest = () => { AppState.currentWord = { id: 2, word: 'other' }; };")
    assert state['toasts'] == ['Moved "consanguinity" to new']


def test_a_merge_keeps_the_servers_explanation():
    assert move("reply.merged = true;")['toasts'] == ['server message']


def test_a_refused_move_confirms_nothing_and_stays():
    state = move("reply = { success: false, error: 'db down' };")
    assert (state['errors'], state['toasts'], state['loads']) == (['db down'], [], [])
