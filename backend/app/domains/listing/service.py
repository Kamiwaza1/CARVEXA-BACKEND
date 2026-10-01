"""Listing evaluation service: fetches a listing, prices it with the existing pricing
service, and judges the asking price against the estimate — refusing to judge at all when
the estimate itself is too uncertain to trust (see pricing/domain.py's confidence_spread_pct,
which is exactly why the RF confidence-signal work happened before this)."""
from app.domains.listing.dao import ListingRepository
from app.domains.listing.domain import ListingEvaluation, Verdict
from app.domains.pricing.service import PricingService
from app.infrastructure.model_store import HIGH_UNCERTAINTY_THRESHOLD

# within +/- this fraction of the estimate counts as "fair", not a verdict either way
FAIR_BAND_PCT = 0.05


class ListingEvaluationService:
    def __init__(self, repository: ListingRepository, pricing: PricingService):
        self._repository = repository
        self._pricing = pricing

    def evaluate(self, url: str) -> ListingEvaluation:
        listing = self._repository.fetch(url)
        estimate = self._pricing.estimate(listing.spec)

        too_uncertain = (
            estimate.confidence_spread_pct is not None
            and estimate.confidence_spread_pct > HIGH_UNCERTAINTY_THRESHOLD
        )
        # a MIN_BID is a starting bid, not an asking price (same reason the training
        # pipeline drops these rows, see notebooks/car_price_model.ipynb section 1) —
        # comparing it to the estimate would as-likely call a normally-priced car
        # "underpriced" just because its auction hasn't reached a real price yet.
        no_comparable_price = listing.listed_price_eur is None or listing.is_auction_bid
        if too_uncertain or no_comparable_price or estimate.price_eur == 0:
            return ListingEvaluation(listing=listing, estimate=estimate, verdict=Verdict.LOW_CONFIDENCE, diff_pct=None)

        diff_pct = (listing.listed_price_eur - estimate.price_eur) / estimate.price_eur
        if diff_pct > FAIR_BAND_PCT:
            verdict = Verdict.OVERPRICED
        elif diff_pct < -FAIR_BAND_PCT:
            verdict = Verdict.UNDERPRICED
        else:
            verdict = Verdict.FAIR

        return ListingEvaluation(listing=listing, estimate=estimate, verdict=verdict, diff_pct=diff_pct)
