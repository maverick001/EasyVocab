"""
Does a sentence actually use a saved word or phrase?

Used to reject a generated sample sentence that describes a word without naming
it. Ordinary inflections count ("populists" for "populist", "gave up" for "give
up"), as do the placeholders saved in phrases ("clear one's name", "pat sb. on
the back"). Derived words do not: "populism" is not "populist".

It errs towards accepting: a few non-words among the generated forms do no harm,
while a missed form would turn a good sentence into an error.

Nothing here touches the database or the network.
"""

import re
import unicodedata

# Forms the spelling rules below cannot produce. Any form of a group matches any
# other, so a word saved as "given up" or "children" works too.
_IRREGULAR = """
arise arose arisen|awake awoke awoken|be am is are was were been being|bear bore borne born
beat beaten|become became|begin began begun|bend bent|bet|bind bound|bite bit bitten|bleed bled
blow blew blown|break broke broken|breed bred|bring brought|build built|burn burnt|buy bought
catch caught|choose chose chosen|cling clung|come came|creep crept|deal dealt|dig dug
do does did done|draw drew drawn|dream dreamt|drink drank drunk|drive drove driven|dwell dwelt
eat ate eaten|fall fell fallen|feed fed|feel felt|fight fought|find found|flee fled|fling flung
fly flew flown|forbid forbade forbidden|forget forgot forgotten|forgive forgave forgiven
freeze froze frozen|get got gotten|give gave given|go goes went gone|grind ground|grow grew grown
hang hung|have has had|hear heard|hide hid hidden|hold held|keep kept|kneel knelt|know knew known
lay laid|lead led|lean leant|leap leapt|learn learnt|leave left|lend lent|lie lay lain|light lit
lose lost|make made|mean meant|meet met|pay paid|ride rode ridden|ring rang rung|rise rose risen
run ran|say said|see saw seen|seek sought|sell sold|send sent|sew sewn|shake shook shaken
shine shone|shoot shot|show shown|shrink shrank shrunk|sing sang sung|sink sank sunk|sit sat
slay slew slain|sleep slept|slide slid|sling slung|smell smelt|sow sown|speak spoke spoken
speed sped|spell spelt|spend spent|spill spilt|spin spun|spit spat|spoil spoilt
spring sprang sprung|stand stood|steal stole stolen|stick stuck|sting stung|stink stank stunk
stride strode stridden|strike struck stricken|string strung|strive strove striven
swear swore sworn|sweep swept|swell swollen|swim swam swum|swing swung|take took taken
teach taught|tear tore torn|tell told|think thought|throw threw thrown|tread trod trodden
understand understood|wake woke woken|wear wore worn|weave wove woven|weep wept|win won
wind wound|withdraw withdrew withdrawn|wring wrung|write wrote written
man men|woman women|child children|person people|mouse mice|louse lice|goose geese
foot feet|tooth teeth|ox oxen|die dice|index indices|matrix matrices|appendix appendices
vertex vertices|medium media|datum data|criterion criteria|phenomenon phenomena
good better best|bad worse worst|far farther farthest further furthest|little less least
many much more most
"""

_GROUPS = {}
for _group in re.split(r"[|\n]", _IRREGULAR.strip()):
    _forms = _group.split()
    for _form in _forms:
        _GROUPS.setdefault(_form, set()).update(_forms)

_POSSESSIVES = {"my", "your", "his", "her", "its", "our", "their", "one's", "whose"}
_REFLEXIVES = {
    "myself", "yourself", "himself", "herself", "itself", "oneself",
    "ourselves", "yourselves", "themselves", "themself",
}
_OWNERS = {"one's", "your", "sb's", "someone's", "somebody's"}
_OBJECTS = {"sb", "sth", "somebody", "someone", "something"}
_GAP = "..."
# "bum you out", "put the challenge in perspective": words may come between a
# verb and the particle that follows it
_PARTICLES = {
    "apart", "around", "aside", "away", "back", "down", "in", "off", "on", "out",
    "over", "through", "up", "with",
}

_TOKEN = re.compile(r"[^\W_]+(?:'[^\W_]+)*")
_NON_LATIN = re.compile(r"[\u0370-\u03ff\u0400-\u04ff\u3040-\u30ff\u3400-\u9fff\uac00-\ud7af]")


def _normalize(text):
    """Lower case, straight apostrophes, no accents."""
    text = unicodedata.normalize("NFKC", text or "").replace("\u2019", "'").replace("\u2018", "'")
    decomposed = unicodedata.normalize("NFD", text.casefold())
    return "".join(c for c in decomposed if not unicodedata.combining(c))


def _spellings(token):
    """The token in both British and American spelling: modelling, tokenised."""
    spellings = {token, re.sub(r"ll(?=(ing|ed|er)$)", "l", token)}
    for old, new in (("is", "iz"), ("iz", "is")):
        spellings.add(re.sub(old + r"(?=(e|ed|es|ing|ation|ations)$)", new, token))
    return spellings


def _forms(token):
    """The token and its inflected forms."""
    forms = {token, token + "s", token + "es", token + "'s", token + "d", token + "ed",
             token + "ing", token + "r", token + "er", token + "st", token + "est"}
    forms |= _GROUPS.get(token, set())
    if len(token) > 1:
        stem, last = token[:-1], token[-1]
        if last == "y":
            forms |= {stem + end for end in ("ies", "ied", "ier", "iest")}
        if last == "e":
            forms.add(stem + "ing")
        if token.endswith("ie"):
            forms.add(token[:-2] + "ying")
        if last == "c":
            forms |= {token + "ked", token + "king"}
        if last == "f":
            forms.add(stem + "ves")
        if token.endswith("fe"):
            forms.add(token[:-2] + "ves")
        if token.endswith("is"):
            forms.add(token[:-2] + "es")
        if token.endswith(("um", "on")):
            forms.add(token[:-2] + "a")
        if token.endswith("us"):
            forms.add(token[:-2] + "i")
        # stop -> stopped, big -> bigger
        if len(token) > 2 and last not in "aeiouwxy" and token[-2] in "aeiou":
            forms |= {token + last + end for end in ("ed", "ing", "er", "est")}
    return forms


def _pattern(phrase):
    """A regex over the space-joined sentence tokens that finds the phrase."""
    tokens = []
    for i, part in enumerate(re.split(r"\.{2,}|\u2026", phrase)):
        if i:
            tokens.append(_GAP)
        tokens += _TOKEN.findall(part)
    # "to tick someone off", "a little something": the first word is optional
    optional_first = len(tokens) > 1 and tokens[0] in {"to", "a", "an", "the"}
    # A placeholder only stands for other words when the phrase has real ones too
    has_real_word = any(t not in _OBJECTS and t != _GAP for t in tokens)

    pieces = []
    for i, token in enumerate(tokens):
        if token == _GAP:
            piece = r"(?:\S+ ){0,6}"
        elif token in _OBJECTS and has_real_word:
            piece = r"(?:\S+ ){1,4}"
        else:
            if token in _OWNERS:
                piece_choices = "|".join(sorted(_POSSESSIVES)) + r"|\S+'s"
            else:
                if token == "oneself":
                    choices = _REFLEXIVES
                else:
                    choices = set().union(*map(_forms, _spellings(token)))
                piece_choices = "|".join(map(re.escape, sorted(choices)))
            piece = f"(?:{piece_choices}) "
            if i == 1 and token in _PARTICLES:
                piece = r"(?:\S+ ){0,3}" + piece
        if i == 0 and optional_first:
            piece = f"(?:{piece})?"
        pieces.append(piece)
    return r"(?<!\S)" + "".join(pieces) if pieces else None


def _alternatives(word):
    """
    The spellings that each count. "BCI (brain computer interface)" is satisfied
    by either the part outside the brackets or the part inside.
    """
    inside = re.findall(r"\(([^()]*)\)", word)
    outside = re.sub(r"\([^()]*\)", " ", word)
    return [a.strip() for a in [outside, *inside] if a.strip()]


def sentence_uses_word(sentence, word):
    """True when the sentence contains the word or phrase, in any ordinary form."""
    text = _normalize(sentence)
    if not text.strip():
        return False
    alternatives = [a for a in _alternatives(_normalize(word)) if not _NON_LATIN.search(a)]
    # A Chinese (or other non-Latin) word gets an English sentence, so there is
    # nothing to look for
    if not alternatives:
        return True
    # A hyphenated word may be written open ("zero day") or closed ("nontrivial")
    spellings = [text, text.replace("-", "")]
    joined = ["".join(f"{t} " for t in _TOKEN.findall(s)) for s in spellings]
    for alternative in alternatives:
        for variant in (alternative, alternative.replace("-", "")):
            pattern = _pattern(variant)
            # A "word" with no letters or digits, such as "%"
            if pattern is None:
                if variant in text:
                    return True
            elif any(re.search(pattern, s) for s in joined):
                return True
    return False
