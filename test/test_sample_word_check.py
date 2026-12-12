"""A generated sample sentence must contain the word it is meant to show."""
import threading

import pytest

import app as module
from utils.word_match import sentence_uses_word

MISSING = 'The politician won the election by making big promises to ordinary workers.'
GOOD = 'A populist claims to speak for ordinary people against a powerful elite.'


@pytest.mark.parametrize('word, sentence', [
    ('populist', GOOD),
    ('populist', 'Populists often blame the elite.'),
    ('Populist', "The populist's speech drew a large crowd."),
    ('give up', 'She gave up smoking last year.'),
    ('stop', 'The bus stopped near the park.'),
    ('carry', 'He carries the bags upstairs.'),
    ('make', 'They are making dinner.'),
    ('lie', 'The cat is lying on the sofa.'),
    ('panic', 'Nobody panicked during the fire drill.'),
    ('knife', 'Keep the knives in the drawer.'),
    ('criterion', 'Price was one of our criteria.'),
    ('analysis', 'Both analyses reached the same result.'),
    ('mouse', 'We found mice in the shed.'),
    ('check and balance', 'Courts are one of the checks and balances.'),
    ('zero-day exploit', 'The hackers used a zero day exploit.'),
    ('naïve', 'It was naive to trust him.'),
    ("Zeno's paradox", 'Zeno’s paradox still puzzles students.'),
    ("clear one's name", 'He fought for years to clear his name.'),
    ('pat sb. on the back', 'Her boss patted her on the back.'),
    ('bring sb up to speed', 'Let me bring the new intern up to speed.'),
    ('think to oneself', 'She thought to herself that it was late.'),
    ('check...off the list', 'I checked milk off the list.'),
    ('a little something', 'I brought you a little something.'),
    ("ruffle sb's feathers", "I didn't mean to ruffle Arthur's feathers."),
    ('data modelling', 'Data modeling shows how tables relate.'),
    ('tokenized', 'A tokenised asset lives on a blockchain.'),
    ('to tick someone off', 'His late replies tick me off.'),
    ('Anti-lock Braking System （ABS）', 'The car has ABS to stop its wheels locking.'),
    ('BCI (brain computer interface)', 'A brain computer interface can move a cursor.'),
    ('民粹', '他是一个民粹主义者。'),
    # A Chinese word gets an English sentence, which cannot be checked
    ('魔法师', 'The famous enchanter lives in a tall tower.'),
    ('Cancun（地名）', 'We spent a week in Cancun.'),
    ('autocorrect', 'Auto-correct changed my message.'),
    ('non-trivial', 'This is a nontrivial finding.'),
    ('bum out', "Don't let that bad grade bum you out."),
    ('put in perspective', 'To put the challenge in perspective, think of the past.'),
])
def test_accepts_the_word_and_its_forms(word, sentence):
    assert sentence_uses_word(sentence, word)


@pytest.mark.parametrize('word, sentence', [
    ('populist', MISSING),
    ('populist', 'Populism is on the rise.'),
    ('give up', 'She gave the book to me and stood up.'),
    ('cat', 'Choose a category first.'),
    ('pat sb. on the back', 'He came back.'),
    ('something', 'He left early.'),
    ('Cancun（地名）', 'We spent a week in Mexico.'),
    ('populist', ''),
])
def test_rejects_a_sentence_without_the_word(word, sentence):
    assert not sentence_uses_word(sentence, word)


def reply(text):
    message = type('Message', (), {'content': text})()
    return type('Response', (), {'choices': [type('Choice', (), {'message': message})()]})


@pytest.fixture
def generate(monkeypatch):
    """
    POST /api/generate-sample with Gemini answering the given replies, one per
    request in the order the requests arrive. A reply may be an exception to
    raise, or a function to call for the text.
    """
    prompts = []
    lock = threading.Lock()
    queue = []

    def fake_completion(client, model, prompt, trace_name):
        with lock:
            prompts.append(prompt)
            next_reply = queue.pop(0)
        if callable(next_reply):
            next_reply = next_reply()
        if isinstance(next_reply, Exception):
            raise next_reply
        return reply(next_reply)

    monkeypatch.setattr(module, 'create_gemini_completion', fake_completion)
    monkeypatch.setattr(module, 'report_api_error', lambda error: None)
    monkeypatch.setattr(module, 'OpenAI', lambda **kw: object())
    monkeypatch.setitem(module.app.config, 'TESTING', True)
    monkeypatch.setitem(module.app.config, 'GEMINI_API_KEY', 'test-key')

    def run(*replies):
        queue.extend(replies)
        client = module.app.test_client()
        with client.session_transaction() as sess:
            sess['logged_in'] = True
        return client.post('/api/generate-sample', json={'word': 'populist'})

    run.prompts = prompts
    return run


def test_sends_two_requests_at_the_same_time(generate):
    # Each request waits for the other, so this only passes if both are in flight
    both = threading.Barrier(2, timeout=5)

    def meet():
        both.wait()
        return GOOD

    assert generate(meet, meet).get_json() == {'success': True, 'sentence': GOOD}


def test_does_not_wait_for_the_slower_request(generate):
    release = threading.Event()
    finished = threading.Event()

    def slow():
        release.wait(timeout=5)
        finished.set()
        return GOOD

    response = generate(slow, GOOD)
    assert response.get_json() == {'success': True, 'sentence': GOOD}
    assert not finished.is_set()
    release.set()


def test_one_miss_costs_no_extra_round(generate):
    response = generate(MISSING, GOOD)
    assert response.get_json() == {'success': True, 'sentence': GOOD}
    assert len(generate.prompts) == 2
    assert generate.prompts[0] == generate.prompts[1]


def test_a_second_pair_is_sent_when_both_miss(generate):
    response = generate(MISSING, MISSING, GOOD, GOOD)
    assert response.get_json() == {'success': True, 'sentence': GOOD}
    # The retry tells Gemini what was wrong with its last sentence
    assert MISSING in generate.prompts[2]


def test_gives_an_error_and_no_sentence_after_two_pairs_miss(generate):
    response = generate(MISSING, MISSING, MISSING, MISSING)
    body = response.get_json()
    assert response.status_code == 502
    assert body['success'] is False
    assert 'sentence' not in body
    assert '"populist"' in body['error']
    assert len(generate.prompts) == 4


def test_empty_replies_are_retried_then_reported(generate):
    response = generate('', '', '', '')
    assert response.status_code == 502
    assert response.get_json()['error'] == 'Gemini returned empty response'


def test_one_failed_request_is_covered_by_the_other(generate):
    response = generate(RuntimeError('rate limited'), GOOD)
    assert response.get_json() == {'success': True, 'sentence': GOOD}


def test_both_requests_failing_is_reported_at_once(generate):
    response = generate(RuntimeError('rate limited'), RuntimeError('rate limited'))
    assert response.status_code == 500
    assert response.get_json() == {'success': False, 'error': 'rate limited'}
    assert len(generate.prompts) == 2
