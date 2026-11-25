from retrieval.config import Settings
from retrieval.retrieval.context_refiner import ContextRefiner
from retrieval.retrieval.concept_disambiguation import ConceptDisambiguator
from retrieval.retrieval.noise_filter import WebNoiseFilter
from retrieval.retrieval.pipeline import Retriever
from retrieval.schemas import CRAGEvaluation, DomainEvaluation, RetrievalResult


def result(chunk_id, text, metadata=None):
    return RetrievalResult(chunk_id, "doc", text, .5, metadata or {"title": "Source", "page_number": 7})


def test_noise_filter_excludes_pure_menu_and_preserves_metadata_on_cleaning():
    menu = result("menu", "Home\nAbout\nContact\nLogin\nRegister")
    mixed = result("mixed", "Home\nAbout\nContact\n\nAgni is the transformative digestive principle described in Ayurveda.")
    kept, report = WebNoiseFilter().filter([menu, mixed])
    assert [item.chunk_id for item in kept] == ["mixed"]
    assert "Home" not in kept[0].text
    assert kept[0].metadata["title"] == "Source"
    assert report["reasons"]["navigation_line"] >= 3


def test_noise_filter_handles_cookie_footer_urls_and_preserves_ayurveda_and_sanskrit():
    cookie = result("cookie", "We use cookies to improve your browsing experience. Accept all cookies. Manage preferences.")
    english = result("english", "Agni is an Ayurvedic term for the body's transformative and digestive capacity.")
    sanskrit = result("sanskrit", "अग्निर्देहे पाचनकार्यं करोति। Agni performs digestive transformation.")
    linked = result("linked", "For a scanned source see https://example.org/text. Agni is explained in the passage.")
    agni_initiative = result("initiative", "The AGNI initiative published a programme update unrelated to Ayurveda.")
    kept, _ = WebNoiseFilter().filter([cookie, english, sanskrit, linked, agni_initiative])
    assert [item.chunk_id for item in kept] == ["english", "sanskrit", "linked", "initiative"]
    assert kept[2].metadata["page_number"] == 7


def test_noise_filter_dry_run_and_all_removed_fallback_are_safe():
    menus = [result("one", "Home\nAbout\nContact"), result("two", "Login\nRegister\nSubscribe")]
    dry_run, audit = WebNoiseFilter(dry_run=True).filter(menus)
    assert dry_run == menus and audit["after"] == 2
    restored, report = WebNoiseFilter().filter(menus)
    assert [item.chunk_id for item in restored] == ["one", "two"]
    assert report["fallback_used"] is True


def test_noise_filter_removes_repeated_navigation_lines_but_keeps_substantive_body_text():
    repeated_menu = result(
        "repeated-menu",
        "About us\nAbout us\nContact\nAgni is described in Ayurveda as transformative digestive fire.",
    )
    kept, report = WebNoiseFilter().filter([repeated_menu])
    assert [item.chunk_id for item in kept] == ["repeated-menu"]
    assert "About us" not in kept[0].text
    assert "Agni is described" in kept[0].text
    assert report["reasons"]["repeated_short_lines"] == 2


def test_noise_filter_does_not_strip_a_single_title_mention_in_legitimate_prose():
    title = "The Agni Treatise"
    passage = result(
        "title-in-prose",
        "The Agni Treatise explains digestive transformation in clear English prose.",
        {"title": title, "page_number": 7},
    )
    cleaned, reasons = WebNoiseFilter().inspect(passage)
    assert cleaned is passage
    assert reasons == {}
    assert "The Agni Treatise" in cleaned.text


def test_noise_filter_removes_only_repeated_title_headings_not_title_prose():
    title = "The Agni Treatise"
    passage = result(
        "duplicate-heading",
        f"{title}\n{title}\nThe chapter explains how Agni supports digestion.",
        {"title": title, "page_number": 7},
    )
    cleaned, reasons = WebNoiseFilter().inspect(passage)
    assert cleaned is not None
    assert cleaned.chunk_id == passage.chunk_id
    assert cleaned.metadata["page_number"] == 7
    assert cleaned.text == "The chapter explains how Agni supports digestion."
    assert reasons["repeated_page_title"] == 2


def test_noise_filter_removes_pure_language_selector_and_preserves_source_url_and_mixed_body():
    selector = result("selector", "English हिंदी मराठी தமிழ்")
    cited_source = result("source-url", "Primary source: https://example.org/vedic/agni#citation-2")
    mixed = result(
        "mixed-inline",
        "Home About Contact\nAgni is the digestive and transformative principle in Ayurveda.",
    )
    kept, report = WebNoiseFilter().filter([selector, cited_source, mixed])
    assert [item.chunk_id for item in kept] == ["source-url", "mixed-inline"]
    assert "https://example.org/vedic/agni#citation-2" in kept[0].text
    assert kept[1].text == "Agni is the digestive and transformative principle in Ayurveda."
    assert report["reasons"]["language_selector"] == 1


def test_noise_filter_keeps_repeated_sanskrit_verses_and_mixed_language_content():
    verse = "अग्निर्देहे पाचनकार्यं करोति।"
    passage = result("verse", f"{verse}\n{verse}\nAgni performs digestive transformation.")
    cleaned, reasons = WebNoiseFilter().inspect(passage)
    assert cleaned is passage
    assert reasons == {}
    assert cleaned.text.count(verse) == 2


def test_noise_filter_audit_shows_bounded_original_and_cleaned_previews_without_secrets():
    passage = result(
        "audit",
        "Home\nAgni explains digestion. API key: should-not-appear-in-audit-preview",
    )
    kept, report = WebNoiseFilter().filter([passage])
    flagged = report["flagged"][0]
    assert kept[0].chunk_id == "audit"
    assert "Home" in flagged["original_preview"]
    assert "Home" not in flagged["cleaned_preview"]
    assert "should-not-appear-in-audit-preview" not in flagged["original_preview"]
    assert "should-not-appear-in-audit-preview" not in flagged["cleaned_preview"]
    assert len(flagged["original_preview"]) <= 180
    assert len(flagged["cleaned_preview"]) <= 180


def test_noise_filter_cleans_the_compressed_vikaspedia_agni_header_without_discarding_its_programme_text():
    actual_shape = result(
        "fccb95ef-e262-4134-bb4e-90dd11c515b1",
        "Ayurveda Gyan Naipunya Initiative (AGNI) — Vikaspedia\n\n"
        "ENGLISHहिंदीमराठीతెలుగుதமிழ்বাংলাঅসমীয়া বাংলা संस्कृत اردوRegisterLoginAgricultureHealthEducationSocial WelfareEnergye-GovernanceRegister for Webinar"
        "Ayurveda Gyan Naipunya Initiative (AGNI)view Contributor SuggestStatus:openShareAyurveda Gyan Naipunya Initiative (AGNI)"
        "Aim of AGNIImplementationHow to applyOther initiatives of CCRASCentral Council for Research in Ayurveda Sciences (CCRAS), Ministry of Ayush, has launched AGNI for physicians practicing Ayurveda.",
        {"title": "Ayurveda Gyan Naipunya Initiative (AGNI) — Vikaspedia", "source_url": "https://vikaspedia.in"},
    )
    cleaned, reasons = WebNoiseFilter().inspect(actual_shape)
    assert cleaned is not None
    assert cleaned.chunk_id == actual_shape.chunk_id
    assert cleaned.metadata["source_url"] == "https://vikaspedia.in"
    assert "RegisterLogin" not in cleaned.text
    assert "ENGLISHहिंदी" not in cleaned.text
    assert "Central Council for Research" in cleaned.text
    assert reasons["language_selector"] >= 1
    assert reasons["inline_navigation_run"] >= 1


def test_agni_programme_is_not_navigation_noise_but_is_excluded_from_a_definition_context_when_concept_evidence_exists():
    programme = result("programme", "Central Council launched the AGNI initiative. Implementation and how to apply are described.", {"title": "Ayurveda Gyan Naipunya Initiative (AGNI) — Vikaspedia"})
    concept = result("concept", "In Ayurveda, Agni is the digestive and transformative fire that supports digestion.")
    kept, _ = WebNoiseFilter().filter([programme])
    assert [item.chunk_id for item in kept] == ["programme"]
    selected, report = ConceptDisambiguator().apply("What is Agni in Ayurveda?", [programme, concept])
    assert [item.chunk_id for item in selected] == ["concept"]
    assert report["deprioritized_chunk_ids"] == ["programme"]
    initiative_query, _ = ConceptDisambiguator().apply("What is the AGNI initiative?", [programme])
    assert [item.chunk_id for item in initiative_query] == ["programme"]


def test_mixed_script_agni_explanation_excludes_programme_but_keeps_ayurvedic_evidence():
    programme = result("programme", "The AGNI initiative explains implementation and how to apply.", {"title": "Ayurveda Gyan Naipunya Initiative (AGNI)"})
    concept = result("concept", "Agni is the digestive and transformative capacity in Ayurveda.")
    selected, report = ConceptDisambiguator().apply("Explain अग्नि in Ayurveda", [programme, concept])
    assert [item.chunk_id for item in selected] == ["concept"]
    assert report["deprioritized_chunk_ids"] == ["programme"]


class _Processor:
    def process(self, query): return query


class _Classifier:
    def classify(self, query): return DomainEvaluation("in_scope", "test")


class _Expander:
    def expand(self, query): return [query]


class _Dense:
    def search(self, *args): return [result("menu", "Home\nAbout\nContact\nLogin"), result("evidence", "Home\n\nAgni is an Ayurvedic digestive principle.")]


class _Sparse:
    def search(self, *args): return []


class _Reranker:
    def __init__(self): self.inputs = []
    def rerank(self, query, items, top_k):
        self.inputs = list(items)
        return self.inputs[:top_k]


class _Crag:
    def evaluate(self, query, items): return CRAGEvaluation("correct", .9, "test")


def test_pipeline_filters_before_reranking_and_reports_timing():
    reranker = _Reranker()
    pipeline = Retriever(_Dense(), _Sparse(), reranker, _Crag(), _Processor(), _Expander(), None, _Classifier(), ContextRefiner(), Settings(candidate_k=2, final_k=2), noise_filter=WebNoiseFilter())
    response = pipeline.retrieve("What is Agni?")
    assert [item.chunk_id for item in reranker.inputs] == ["evidence"]
    assert "Home" not in reranker.inputs[0].text
    assert response.results[0].chunk_id == "evidence"
    assert response.retrieval_metadata["noise_filter"]["before"] == 2
    timings = response.retrieval_metadata["timings_ms"]
    assert "reranker_inference" in timings
    assert "orchestration_unattributed" in timings


def test_pipeline_passes_cleaned_vikaspedia_text_to_reranking_and_keeps_concept_context_first():
    noisy = result(
        "programme",
        "Ayurveda Gyan Naipunya Initiative (AGNI) — Vikaspedia\nENGLISHहिंदीमराठीతెలుగుதமிழ்বাংলা संस्कृत اردوRegisterLoginAgricultureHealthEducation"
        "Social WelfareEnergye-GovernanceRegister for WebinarAyurveda Gyan Naipunya Initiative (AGNI)view Contributor SuggestStatus:openShare"
        "Central Council for Research in Ayurveda Sciences launched the AGNI initiative and explains implementation.",
        {"title": "Ayurveda Gyan Naipunya Initiative (AGNI) — Vikaspedia"},
    )
    concept = result("concept", "Agni is the digestive fire and transformative capacity described in Ayurveda.")

    class Dense:
        def search(self, *args): return [noisy, concept]

    class RecordingReranker:
        def __init__(self): self.items = []
        def rerank(self, query, items, top_k): self.items = list(items); return self.items

    reranker = RecordingReranker()
    pipeline = Retriever(Dense(), _Sparse(), reranker, _Crag(), _Processor(), _Expander(), None, _Classifier(), ContextRefiner(), Settings(candidate_k=2, final_k=2), noise_filter=WebNoiseFilter())
    response = pipeline.retrieve("What is Agni in Ayurveda?")
    assert "RegisterLogin" not in reranker.items[0].text
    assert [item.chunk_id for item in response.results] == ["concept"]
    assert response.retrieval_metadata["concept_disambiguation"]["deprioritized_chunk_ids"] == ["programme"]
