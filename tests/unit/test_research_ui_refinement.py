"""Static checks for the research-interface UI refinement (progressive disclosure of model limitations).
Presentation only: the backend, data and model are covered by test_research_stage6.py and the data integrity check.
Stage 8: the methodology page moved from /research/limitations to the Model insights page (/model, components/platform/model-view.tsx);
the concise disclaimer wording changed (approved identity). The same statements are asserted at their new location.
"""
import pathlib
import re

ROOT = pathlib.Path(__file__).resolve().parents[2]
VIEW = (ROOT / "components" / "research" / "research-view.tsx").read_text(encoding="utf-8")
SHARED = (ROOT / "components" / "research" / "research-shared.tsx").read_text(encoding="utf-8")
LIMVIEW = (ROOT / "components" / "platform" / "model-view.tsx").read_text(encoding="utf-8")
LIMPAGE = (ROOT / "app" / "model" / "page.tsx").read_text(encoding="utf-8")
NEW = "\n".join([SHARED, LIMVIEW, LIMPAGE, VIEW])


def test_new_research_ui_files_keep_neutral_styling_and_no_forbidden_claims():
    # same rules as test_research_ui_has_no_status_colours_or_forbidden_claims, applied to the new files
    assert not re.search(r"\bst-(normal|approach|warning|danger)", NEW), "status colour tokens used"
    assert not re.search(r"\b(bg|text|border)-(red|green|amber|rose|emerald|lime|orange)-", NEW), "traffic-light colours used"
    for bad in ("SHAP", "Shapley", "flood alert", "Flood alert", "24-hour forecast", "real-time rainfall", "Live rainfall"):
        assert bad not in NEW, bad


def test_station_page_no_longer_renders_the_limitations_card():
    assert "<Limitations" not in VIEW and "ModelLimitations" not in VIEW and 'testid="limitations"' not in VIEW
    assert "LIMITATIONS_HREF" in VIEW and "LIMITATIONS_HREF = '/model#limitations'" in SHARED
    assert "<Disclaimer />" in VIEW and "<ResearchSources meta={meta} />" in VIEW


def test_concise_disclaimer_and_rainfall_caveat_retained():
    assert "not an operational flood-warning system" in SHARED and "experimental statistical estimates for past events" in SHARED
    assert "does not provide live flood monitoring, alerts or flood forecasts." in SHARED
    assert 'data-testid="timing-caveat">{e.rainfall.timing_caveat}' in VIEW            # rainfall context still carries the caveat
    assert "{meta.config.disclaimer}" in LIMVIEW                                        # full config statement still displayed


def test_probability_card_keeps_qualifications_and_adds_about_this_estimate():
    for hook in ('data-testid="period-statement"', 'data-testid="conditional-note"', 'data-testid="association-note"',
                 'data-testid="probability-value"', 'data-testid="ineligible-reasons"'):
        assert hook in VIEW, hook
    about = VIEW[VIEW.index("function AboutEstimate"):VIEW.index("function EventPanel")]
    assert "<details" in about and "<summary" in about and "About this estimate" in about
    for s in ("frozen logistic-regression research model", "statistical associations", "not causes",
              "conditional on the warning level already having been reached", "does not predict whether or when a future flood",
              "not live rainfall or live gauge observations", "in-sample"):
        assert s in about, s
    assert "threshold" not in about.lower()


def test_methodology_page_keeps_every_limitation_statement():
    lim = SHARED[SHARED.index("export function ModelLimitations"):]
    for s in ("c.model_text.what", "c.model_text.association", "c.model_text.conditional", "meta.model?.n_train",
              "training_population.river", "training_population.unknown_type", "c.eligibility.min_earlier_events",
              "small and not statistically certain on held-out years", "estimates for those events are in-sample",
              "No alert threshold is applied", "It makes no 24-, 48- or 72-hour forecast", "c.rainfall.timing_caveat",
              "it is not available in real time", "matched all saved Stage 3 predictions exactly"):
        assert s in lim, s
    assert "meta.config.eligibility.requires" in LIMVIEW
    assert "research<ResearchMeta>('meta')" in LIMVIEW                                  # same read-only endpoint, no new API
