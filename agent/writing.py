"""Local editorial pipeline. Model calls propose prose; source excerpts and URLs stay grounded."""
from contextvars import ContextVar
import re
from pathlib import Path
from unicodedata import decimal

import site_guides

GUIDES = Path(__file__).with_name("guides")
VERSION = 6
# Each queued request reports only its own progress.
report_stage = ContextVar("editorial_progress", default=lambda message: None)
STRING = {"type": "string"}
TONES = ("balanced", "technical", "concise", "story")
LENGTHS = ("short", "medium", "detailed")
URL = re.compile(r"""https?://[^\s<>"\]]+""", re.I)
TAGS = re.compile(r"(?<!\w)#[\w]+")
KINDS = ("event", "result", "count", "date", "work", "experience", "credit", "request", "conflict")
FACT = {"type": "object", "properties": {
    "source": STRING, "kind": {"type": "string", "enum": list(KINDS)}, "quote": STRING,
}, "required": ["source", "kind", "quote"]}
OUTPUT_FIELDS = {
    "caption": STRING,
    "title": STRING,
    "unresolved_questions_ar": {
        "type": "string",
        "description": "Egyptian Arabic questions ONLY for actual conflicts or missing essential facts; empty string if clear.",
    },
}
EXTRACT = """You select verified evidence for a personal LinkedIn post. Copy short, EXACT, contiguous
excerpts in the original language from named sources. Return the exact source key for every excerpt.
Select author priorities first: outcome, placement/tie, track, event name, organization/university,
exact project spelling, implemented work, author's own role, full date, total count with unit,
personal firsts, and requested credits or style instructions.
Separate other people's reference posts from the author's voice even inside mixed notes.
Include both sides of any dispute or uncertainty. Captions on photos and READMEs are secondary evidence;
a filename is never evidence. Use up to 24 excerpts per batch. Skip URLs, generic praise, sample
hashtags, signatures, private IDs, and unsupported inferences."""

CLICHES = (
    "delighted to announce", "thrilled to share", "proud and honored", "i am humbled",
    "game-changer", "game changer", "revolutionize", "pivotal moment",
    "unwavering support", "holding up under pressure", "held up under pressure",
    "testament to", "in conclusion", "ever-evolving", "navigating the landscape",
)
RANK_WORDS = {"first": "1st", "1st": "first", "second": "2nd", "2nd": "second", "third": "3rd", "3rd": "third"}
FUTURE_MARKERS = re.compile(r"\b(?:planned|upcoming|roadmap|future|next|todo|backlog|later)\b", re.I)
TEAM_HINT = re.compile(
    r"\b(?:team|teams|teammates?|we|our|us|group|partner|co-?founder|classmates?|colleagues?|together|joint|shared|tied)\b"
    r"|تيم|فريق|مع بعض|انا و|أنا و|صحبي|صاحبي|زملا|مشترك|مناصفة|وصلنا|كسبنا|فزنا|عملنا|بنينا|طورنا|شاركنا",
    re.I,
)
ROADMAP_LINE = re.compile(r"(?:^|\n|\.)\s*(?:roadmap|todo|planned|future\s+work|لسه في الخطة)\s*[:：-]\s*([^\n.]+)", re.I)
STATUS_REPORT_PREFIX = re.compile(r"^(?:تمت?\s+(?:إضافة|تعديل|تحديث|التأكد|حفظ|إزالة)|الملاحظات\s*:)")


def urls(text):
    found = []
    for match in URL.finditer(text):
        url = match.group().rstrip(".,;:!،؛。")
        while url.endswith(")") and url.count(")") > url.count("("):
            url = url[:-1]
        if url not in found:
            found.append(url)
    return found


def clean(text):
    return " ".join(text.split())


def normalize_match(text):
    text = re.sub(r"[\u200b-\u200f\ufeff]", "", text)
    text = text.translate(str.maketrans({
        "\u2018": "'", "\u2019": "'", "\u201c": '"', "\u201d": '"',
        "\u2013": "-", "\u2014": "-", "،": ",", "؛": ";",
    }))
    text = re.sub(r"\s+([.,;:!?])", r"\1", text)
    return clean(text)


def match_excerpt(quote, source_text):
    cleaned_quote = clean(quote)
    cleaned_source = clean(source_text)
    if not cleaned_quote or not cleaned_source:
        return ""
    if cleaned_quote in cleaned_source:
        return cleaned_quote
    # Normalize typography only; even a one-digit change or negation is material.
    # Look up spans in the normalized source and return original source characters.
    punctuation = str.maketrans({"‘": "'", "’": "'", "“": '"', "”": '"', "–": "-", "—": "-",
                                 "،": ",", "؛": ";"})
    norm_quote = normalize_match(quote)
    if not norm_quote:
        return ""
    pieces = []
    for match in re.finditer(r"\s+|[^\s]", cleaned_source):
        raw = match.group()
        if raw in "\u200b\u200c\u200d\u200e\u200f\ufeff":
            continue
        char = " " if raw.isspace() else raw.translate(punctuation)
        if char in ".,;:!?" and pieces and pieces[-1][0] == " ":
            pieces.pop()
        pieces.append((char, match.start(), match.end()))
    offset = "".join(piece[0] for piece in pieces).find(norm_quote)
    if offset == -1:
        return ""
    return cleaned_source[pieces[offset][1]:pieces[offset + len(norm_quote) - 1][2]]


def digits(text):
    normalized = "".join(str(decimal(c)) if c.isdecimal() else c for c in text)
    tokens = set(re.findall(r"(?<!\w)\d+(?!\w)", normalized))
    # Also include normalized thousands-grouped numbers like 10,000 or 10.000 -> 10000
    for grouped in re.findall(r"(?<!\w)\d{1,3}(?:[,.]\d{3})+(?!\w)", normalized):
        tokens.add(re.sub(r"[,.]", "", grouped))
    return tokens


def sanitize_prose(text):
    text = text.translate(str.maketrans({
        "\u2018": "'", "\u2019": "'", "\u201c": '"', "\u201d": '"', "\u2014": "-",
    }))
    text = re.sub(r"\*\*([^*\n]+)\*\*", r"\1", text)
    text = re.sub(r"__([^_\n]+)__", r"\1", text)
    text = re.sub(r"(?m)^#{1,6}\s+", "", text)
    text = re.sub(r"`([^`\n]+)`", r"\1", text)
    text = re.sub(r"[ \t]+\n", "\n", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def editorial_context(context):
    """Recover a pasted English reference only when the Arabic author identifies it."""
    notes = context["notes"]
    if context.get("reference") or not re.search(
            r"(?:البوست|الكلام|المنشور|بوست)[^\n]{0,65}(?:صحبي|صاحبي|زميلي|زميلتي|زميل ليا)", notes):
        return context
    paragraphs = re.split(r"\n\s*\n", notes)
    spans = [i for i, part in enumerate(paragraphs) if re.search(r"[A-Za-z]{3,}", part)
             and not re.search(r"[\u0621-\u064a]", part)]
    if not spans or spans != list(range(spans[0], spans[-1] + 1)):
        return context
    reference = "\n\n".join(paragraphs[spans[0]:spans[-1] + 1]).strip()
    own = "\n\n".join(paragraphs[:spans[0]] + paragraphs[spans[-1] + 1:]).strip()
    if len(reference.split()) < 35 or not own:
        return context
    return {**context, "notes": own, "reference": reference}


def source_map(context):
    sources = {"notes": context["notes"], "reference": context.get("reference", ""),
               "README": context.get("readme", ""), "revision": context.get("revision", "")}
    for index, file in enumerate(context.get("evidence", []), 1):
        sources[f"file {index}"] = file.get("facts", "")
    return {key: value for key, value in sources.items() if value.strip()}


def evidence_batches(sources):
    batch = {}
    for key, value in sources.items():
        # Split long source documents on word boundaries within local context budget.
        words = value.split()
        while words:
            length = 0
            count = 0
            for word in words:
                if count and length + len(word) > 4700:
                    break
                count += 1
                length += len(word) + 1
            piece = " ".join(words[:count])
            words = words[count:]
            if key in batch or sum(map(len, batch.values())) + len(piece) > 5400:
                yield batch
                batch = {}
            batch[key] = piece
    if batch:
        yield batch


def extract(ask, sources, author):
    facts = []
    ignored = False
    for batch in evidence_batches(sources):
        result = ask(EXTRACT, {"author": author, "sources": batch},
                     {"facts": {"type": "array", "items": FACT, "maxItems": 24}}, tokens=2200)
        for entry in result["facts"]:
            if not isinstance(entry, dict):
                ignored = True
                continue
            key, kind, quote = (entry.get(k) for k in ("source", "kind", "quote"))
            if not isinstance(key, str) or key not in batch or kind not in KINDS or not isinstance(quote, str):
                ignored = True
                continue
            matched = match_excerpt(quote, batch[key])
            if not matched:
                ignored = True
                continue
            row = {"source": key, "kind": kind, "quote": matched}
            if row not in facts:
                facts.append(row)
    return facts, ignored


def _split_evidence(facts):
    evidence, reference = [], []
    for fact in facts:
        if fact["source"] == "reference":
            reference.append(fact)
        else:
            evidence.append(fact)
    return evidence, reference


def _roadmap_terms(sources):
    text = "\n".join(v for k, v in sources.items() if k != "reference")
    terms = []
    for match in ROADMAP_LINE.finditer(text):
        for chunk in re.split(r"[,;/]|\band\b", match.group(1), flags=re.I):
            words = [w.lower() for w in re.findall(r"[A-Za-z]{3,}", chunk)
                     if w.lower() not in {"and", "the", "for", "with", "csv"}]
            phrase = " ".join(words[:3]).strip()
            if len(phrase) >= 5 and phrase not in terms:
                terms.append(phrase)
    return terms


def credited_spellings(sources):
    if not re.search(r"مينشن|منشن|\b(?:mention|tag|credit)\b", sources.get("notes", "") + " " + sources.get("revision", ""), re.I):
        return []
    candidates = []
    for key in ("notes", "reference"):
        for line in sources.get(key, "").splitlines():
            name = line.strip()
            if re.fullmatch(r"[A-Z][a-zA-Z'’-]+(?: [A-Z][a-zA-Z'’-]+){1,3}", name) and name not in candidates:
                candidates.append(name)
    return candidates


def checks(title, caption, sources, author, *, category="other", review=""):
    fixable, advisory = [], []
    text = title + "\n" + caption
    original = "\n".join(sources.values())
    non_ref = "\n".join(v for k, v in sources.items() if k != "reference")

    if author and re.search(r"(?<!\w)" + re.escape(author) + r"(?!\w)", text, re.I):
        fixable.append(f"Remove the account holder's own name ({author}) from third-person/teammate references.")

    if category in {"hackathons", "competitions"}:
        team_result = re.search(r"(?:our team|my team|we)\b[^.!?\n]{0,100}\b(?:won|secured|placed|tied|earned)\b|كسبنا|فزنا|حصلنا", original, re.I)
        individual = re.sub(r"\b(?:[\w'-]+\s+){1,5}and I\b", "we", caption, flags=re.I)
        if team_result and re.search(r"\bI\s+(?:won|secured|placed|tied|earned)\b[^.!?\n]{0,55}\b(?:place|prize|rank|first|second|third)\b", individual, re.I):
            fixable.append("Credit the team for its placement. Say our team or we for this result; keep personal experiences in first person.")
    notes = sources.get("notes", "")
    if category == "competitions" and re.search(r"وصلنا (?:لل|ال)نهائي|تأهلنا|we (?:reached|qualified|advanced)", notes, re.I):
        if re.search(r"(?:^|[.!?]\s+)I (?:reached|qualified|advanced|was a finalist)", caption, re.I):
            fixable.append("Credit the team for reaching the final. Use 'we' or 'our team' for the qualification.")
    if category == "hackathons" and not sources.get("revision"):
        project_first = re.search(r"(?:أول|اول)\s+(?:هاك[اث]+ون|هاكثون)\s+(?:لي?\s*|بالنسبة ل)(?:ل?مشروع)|(?:project.s first hackathon|first hackathon for (?:the|our) project)", notes, re.I)
        if project_first and not re.search(r"(?:first|debut)[^.?!]{0,65}(?:project|prototype|both)|(?:project|prototype|[A-Z][\w'-]+['’]s)\b.{0,40}(?:first hackathon|debut)|first hackathon for", caption, re.I):
            fixable.append("Cover the separate first hackathon for the project as well as the author's first. One simple sentence can state both.")
    presence = re.search(r"بحضور|في حضور|in the presence of", notes, re.I)
    if presence and re.search(r"attend(?:ed|ing) (?:sessions|lectures|talks)|learn(?:ed|ing) from (?:the |distinguished |prominent )*(?:scientists|scientific figures|academics)", caption, re.I):
        if not re.search(r"محاضرات|(?:حضرنا|حضرت) جلسات|attended (?:sessions|lectures|talks)", original, re.I):
            fixable.append("Only the academics' presence is supported. Remove claims about attending their sessions or learning from them.")
    for name in credited_spellings(sources):
        first = name.split()[0]
        if re.search(r"\b" + re.escape(first) + r"\b", caption, re.I) and name.casefold() not in caption.casefold():
            fixable.append("Keep the original full spelling of this credited name: " + name)

    extra = digits(text) - digits(original)
    if extra:
        fixable.append("Remove or verify unsupported numbers: " + ", ".join(sorted(extra)))
    if category == "certificates":
        ref_only_nums = (digits(text) & digits(sources.get("reference", ""))) - digits(non_ref)
        if ref_only_nums:
            fixable.append("Remove numbers taken only from the reference post unless confirmed for the author: " + ", ".join(sorted(ref_only_nums)))

    for count, unit in re.findall(r"(?:among|total of|field of|out of)\s+(\d[\d,.]*)\s+(teams?|participants?|entries?|projects?)\b", original, re.I):
        num = re.escape(count)
        u = {"entry": "entr(?:y|ies)", "entries": "entr(?:y|ies)"}.get(unit.lower(), re.escape(unit.rstrip("s")) + r"s?")
        bad = (
            rf"\b(?:against|competing with|beat|outperformed)\s+{num}\s+{u}\b"
            rf"|\b{num}\s+(?:other|competing)\s+{u}\b"
        )
        if re.search(bad, text, re.I):
            fixable.append(f"Fix total count scope: '{count} {unit}' includes the author's team (use 'among {count} {unit}' or 'one of {count} {unit}', not 'against {count}' or '{count} other').")

    for rank in re.findall(r"\b(?:joint|shared|tied)\s+(?:for\s+)?(first|second|third|1st|2nd|3rd)\b", original, re.I):
        r_low = rank.lower()
        alt = RANK_WORDS[r_low]
        rank_pat = rf"\b(?:{r_low}|{alt})\s+place\b"
        tie_pat = r"\b(?:joint|shared|tied|tie)\b"
        if re.search(rank_pat, title, re.I) and not re.search(tie_pat, title, re.I):
            fixable.append(f"Preserve joint/shared placement in the title (e.g. 'Joint {rank.capitalize()} Place').")
        if re.search(rank_pat, caption, re.I) and not re.search(tie_pat, caption, re.I):
            fixable.append(f"Preserve joint/shared placement in the caption (do not omit 'Joint'/'Shared').")

    if category == "certificates":
        notes_text = sources.get("notes", "")
        if re.search(r"ماخدتش شهادة|بدون شهادة|لا شهادة|ما امتحنتش|مفيش شهادة|no certificate|without (?:a )?certificate|didn'?t take (?:an? )?exam|attended only", notes_text, re.I):
            if re.search(r"\b(?:earned|received|awarded|certified|certification|passed the exam)\b", text, re.I):
                fixable.append("Author notes explicitly state no certificate/exam was earned; use 'attended' and remove certification/exam claims.")

    if category == "competitions":
        notes_text = sources.get("notes", "")
        ranks_found = {RANK_WORDS.get(r.lower(), r.lower()) if r.lower() in {"1st", "2nd", "3rd"} else r.lower()
                       for r in re.findall(r"\b(first|second|third|1st|2nd|3rd)\s+place\b", original, re.I)}
        uncertain = bool(re.search(r"مش متأكد|مش فاكر|not sure|uncertain", notes_text, re.I)) or len(ranks_found) > 1
        if uncertain:
            checked_ranks = ranks_found or {"first", "second", "third"}
            for r in checked_ranks:
                alt = RANK_WORDS[r]
                if re.search(rf"\b(?:{r}|{alt})\s+place\b", text, re.I):
                    fixable.append(f"Placement is disputed/uncertain across sources; omit specific rank ('{r} place') from title/caption and ask in unresolved_questions_ar.")
            if not review.strip():
                fixable.append("Ask the author in Egyptian Arabic inside unresolved_questions_ar to clarify the disputed placement.")

    if category == "projects":
        for term in _roadmap_terms(sources):
            pattern = r"\b" + r"\s+".join(re.escape(w) for w in term.split()) + r"\b"
            for match in re.finditer(pattern, caption, re.I):
                window = caption[max(0, match.start() - 60):min(len(caption), match.end() + 60)]
                if not FUTURE_MARKERS.search(window):
                    fixable.append(f"Roadmap/planned feature '{term}' must not be presented as already implemented in the current version.")

    for cliché in CLICHES:
        if cliché in text.lower() and cliché not in non_ref.lower():
            fixable.append(f"Remove AI/corporate cliché '{cliché}' and use direct plain language.")

    if re.search(r"\[(?:link|url|name|date|project|insert[^\]]*)\]", text, re.I):
        fixable.append("Remove bracketed placeholder text from the caption/title.")

    if re.search(r"(?<!\w)@[\w]", text):
        fixable.append("Write people's names as plain text without '@' handles.")

    # Detect accidental Arabic words in English caption/title unless identical to a quoted Arabic proper token in notes
    for ar in re.findall(r"[\u0600-\u06FF]{3,}", text):
        if ar not in non_ref:
            fixable.append(f"Remove stray non-English token '{ar}' from the English post.")
            break

    # Solo vs team pronoun guard: avoid switching to "we"/"our" when no team is mentioned
    solo_explicit = bool(re.search(r"لوحدي|بمفردي|\bsolo\b", non_ref, re.I))
    if non_ref.strip() and (solo_explicit or (category != "hackathons" and not TEAM_HINT.search(non_ref))):
        if re.search(r"\b(?:we|our|ourselves)\b", caption, re.I):
            fixable.append("No team is mentioned in the author's notes or evidence; use first-person singular ('I'/'my') instead of 'we'/'our'.")

    # Detect duplicate sentences inside the caption
    sentences = [clean(s).casefold() for s in re.split(r"(?<=[.!?])\s+|\n+", TAGS.sub("", caption)) if len(clean(s)) >= 25]
    if len(sentences) != len(set(sentences)):
        fixable.append("Remove duplicated or repeated sentences in the caption.")

    return fixable, advisory


def _clean_review(raw_review):
    text = (raw_review or "").strip()
    if not text:
        return ""
    kept = []
    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue
        if STATUS_REPORT_PREFIX.match(line) and "؟" not in line and "?" not in line:
            continue
        kept.append(line)
    return "\n".join(dict.fromkeys(kept))


def _finalize_caption(raw_caption, limit):
    caption = sanitize_prose(URL.sub("", raw_caption))
    tags = set()

    def keep_tag(match):
        tag = match.group().casefold()
        if tag in tags or len(tags) >= limit:
            return ""
        tags.add(tag)
        return match.group()

    caption = TAGS.sub(keep_tag, caption)
    lines = [re.sub(r"[ \t]+", " ", line).strip() for line in caption.splitlines()]
    caption = "\n".join(lines).strip()
    caption = re.sub(r"\n{3,}", "\n\n", caption)
    return caption


def _human_issues_ar(fixable):
    translations = []
    for issue in fixable:
        if issue.startswith("Cover the separate first"):
            translations.append("كلامك ذكر أول هاكثون للمشروع كمان. اتأكد إن الكابشن وضّح التفصيلتين.")
        elif issue.startswith("Only the academics"):
            translations.append("المصدر ذكر حضور شخصيات علمية. راجع أي كلام عن محاضراتهم أو التعلم منهم.")
        elif issue.startswith("Credit the team"):
            translations.append("النتيجة الجماعية اتكتبت بصيغة فردية. راجع الجملة اللي بتذكر المركز.")
        elif issue.startswith("Keep the original full spelling"):
            translations.append("راجع تهجئة اسم الزميل " + issue.split(": ", 1)[1])
        elif "account holder's own name" in issue:
            translations.append("راجع ذكر اسم صاحب الحساب ضمن الكلام المكتوب بصيغة المتكلم.")
        elif "unsupported numbers" in issue:
            nums = issue.split(": ", 1)[1]
            translations.append("أرقام محتاجة مصدر أو تصحيح: " + nums)
        elif "reference post unless confirmed" in issue:
            nums = issue.split(": ", 1)[1]
            translations.append("أرقام من البوست المرجعي مش مؤكدة لصاحب البوست: " + nums)
        elif "total count scope" in issue:
            translations.append("العدد الإجمالي يشمل فريقك. صحّح وصف عدد المنافسين (استخدم among/one of بدل against).")
        elif "Preserve joint/shared placement in the title" in issue:
            translations.append("العنوان ذكر المركز وأسقط كلمة التعادل/المناصفة (Joint/Shared).")
        elif "Preserve joint/shared placement in the caption" in issue:
            translations.append("الكابشن أسقط وصف المناصفة/التعادل (Joint/Shared) في الترتيب.")
        elif "no certificate/exam" in issue:
            translations.append("الملاحظات بتقول إنك حضرت من غير شهادة أو امتحان؛ اتأكد إن النص مش بيقول شهادة معتمدة.")
        elif "disputed/uncertain" in issue:
            translations.append("في اختلاف أو عدم تأكد بخصوص الترتيب؛ راجع إزالة الترتيب المختلف عليه من النص.")
        elif "Roadmap/planned feature" in issue:
            translations.append("في ميزة من خارطة الطريق (Roadmap) اتكتبت كأنها شغالة حاليًا. راجعها.")
        elif "plain text without '@'" in issue:
            translations.append("استخدم أسماء الأشخاص كنص عادي في الكابشن بدون @.")
        elif "cliché" in issue or "placeholder" in issue or "non-English" in issue:
            translations.append(issue)
        elif "first-person singular" in issue:
            translations.append("البوست فردي حسب كلامك؛ اتأكد إنه بصيغة المفرد (I/my) مش (we/our).")
        elif "duplicated or repeated sentences" in issue:
            translations.append("في جملة متكررة جوه الكابشن؛ راجع الصياغة.")
    return list(dict.fromkeys(translations))


def compose(ask, category, context, author, limit, links, *, tone="balanced", length="medium", existing_facts=None):
    if tone not in TONES:
        tone = "balanced"
    if length not in LENGTHS:
        length = "medium"
    context = editorial_context(context)
    rules = "\n".join((GUIDES / f"{key}.md").read_text() for key in ("common", category))
    sources = source_map(context)
    source_links = urls("\n".join(sources.values()))
    demo = context.get("demo_url", "")
    routes = site_guides.select([*links, *source_links, demo], readme=bool(context.get("readme")), demo=demo)
    rules += "\n\n" + site_guides.prompt(routes)
    report_stage.get()("استخراج المقتطفات ومطابقتها بالمصادر")

    if context.get("revision") and existing_facts:
        facts = list(existing_facts)
        ignored = False
        if context["revision"].strip():
            rev_facts, rev_ignored = extract(ask, {"revision": context["revision"]}, author)
            ignored = rev_ignored
            for row in rev_facts:
                if row not in facts:
                    facts.append(row)
    else:
        facts, ignored = extract(ask, sources, author)

    if not facts and context["notes"].strip():
        # Fallback if notes had valid concise content but extraction returned nothing
        for line in context["notes"].splitlines():
            line = clean(line)
            if line:
                facts.append({"source": "notes", "kind": "experience", "quote": line[:400]})
    if not facts:
        raise ValueError("محتاج معلومة واضحة أكتب منها. اكتب جملة عن اللي حصل أو دورك في الإنجاز.")

    brief_size = sum(len(f["quote"]) + 60 for f in facts)
    if brief_size + len(context["notes"]) + len(context.get("revision", "")) + len(context.get("caption", "")) > 16500:
        raise ValueError("المواد أكبر من سياق الكتابة المحلي. اختار الملفات المرتبطة بالبوست أو اختصر المرجع.")

    evidence_excerpts, reference_excerpts = _split_evidence(facts)
    brief = {
        "account_holder": author,
        "tone": tone,
        "length": length,
        "author_notes": context["notes"],
        "evidence_excerpts": evidence_excerpts,
        "hashtag_limit": limit,
        "caption_character_budget": 2998 - len("\n".join(links)),
    }
    names = credited_spellings(sources)
    if names:
        brief["original_name_spellings_for_requested_credits"] = [n for n in names if n.casefold() != author.casefold()]
    if reference_excerpts:
        brief["reference_excerpts"] = reference_excerpts
    if context.get("revision"):
        brief.update(current_caption=context.get("caption", ""), requested_change=context["revision"])

    report_stage.get()("كتابة المسودة الإنجليزية")
    draft = ask(rules, brief, OUTPUT_FIELDS, tokens=1200)
    fixable, _ = checks(draft["title"], draft["caption"], sources, author, category=category,
                        review=draft.get("unresolved_questions_ar", ""))
    review_prompt = rules + "\n" + (GUIDES / "review.md").read_text()
    report_stage.get()("مراجعة المسودة مع كلامك والمصادر")
    result = ask(review_prompt, {**brief, "proposed": draft, "issues_to_check": fixable}, OUTPUT_FIELDS, tokens=1200)

    title = sanitize_prose(URL.sub("", TAGS.sub("", result["title"]))).rstrip(".")
    caption = _finalize_caption(result["caption"], limit)
    review_text = _clean_review(result.get("unresolved_questions_ar", ""))
    fixable, _ = checks(title, caption, sources, author, category=category, review=review_text)

    if fixable:
        report_stage.get()("تصحيح النقاط اللي ظهرت في المراجعة")
        repaired = ask(
            review_prompt,
            {**brief, "proposed": {"title": title, "caption": caption, "unresolved_questions_ar": review_text},
             "issues_to_check": fixable},
            OUTPUT_FIELDS,
            tokens=1200,
        )
        repaired_title = sanitize_prose(URL.sub("", TAGS.sub("", repaired["title"]))).rstrip(".")
        title = repaired_title or title
        repaired_caption = _finalize_caption(repaired["caption"], limit)
        if repaired_caption and re.search(r"[A-Za-z]", TAGS.sub("", repaired_caption)):
            caption = repaired_caption
        review_text = _clean_review(repaired.get("unresolved_questions_ar", "")) or review_text
        fixable, _ = checks(title, caption, sources, author, category=category, review=review_text)

    if not caption or not re.search(r"[A-Za-z]", TAGS.sub("", caption)):
        raise ValueError("الموديل مرجّعش كابشن إنجليزي صالح. زوّد وصف الإنجاز.")

    notices = _human_issues_ar(fixable)
    if ignored:
        notices.append("في مقتطف ماطابقش الأصل بدقة واتشال من سجل الأدلة. راجع اكتمال التفاصيل.")
    if re.search(r"مينشن|منشن|\b(?:mention|tag)\b", context["notes"] + " " + context.get("revision", ""), re.I):
        notices.append("الأسماء في الكابشن نص عادي. المنشن القابل للضغط محتاج اختيار الحساب داخل LinkedIn.")

    if links:
        caption += "\n\n" + "\n".join(links)
    if len(caption) > 3000:
        raise ValueError("النص والروابط تجاوزوا 3000 حرف. قلّل الروابط أو اختصر الوصف.")

    final_review = "\n".join(dict.fromkeys(filter(None, [review_text, *notices])))
    return {
        "title": title,
        "caption": caption,
        "review": final_review,
        "facts": facts,
        "pipeline_version": VERSION,
        "site_guides": routes,
    }
