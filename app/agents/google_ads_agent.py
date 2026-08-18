import json
import os
import re
import logging
from typing import List, Dict, Any,Optional
from urllib.parse import urlparse

logger = logging.getLogger(__name__)


class GoogleAdsAgent:
    """
    Agent responsible for analyzing competitor ad creatives, fetching raw intelligence,
    and generating strategy insights (ad copy gaps, media formats, positioning summaries).
    """

    MAX_FACT_ADS = 15 

    PLACEHOLDER_SNIPPET_PATTERN = re.compile(
        r"^(TEXT|VIDEO|IMAGE)\s+ad campaign by\s+.+$", re.IGNORECASE
    )
 
    REQUIRED_RESPONSE_KEYS = {
        "ad_copy_strategy_gap",
        "media_format_gap",
        "positioning_summary",
        "recommendations",
    }
 
    _gemini_client = None 

    def _extract_domain_or_name(self, website_url: str = "", company_name: str = "") -> str:
        """Extracts clean domain (e.g. 'brototype.com') or falls back to company name."""
        if website_url:
            website_url = website_url.strip()
            if not website_url.startswith(("http://", "https://")):
                website_url = f"https://{website_url}"
                
            netloc = urlparse(website_url).netloc or website_url
            clean_domain = netloc.replace("www.", "").strip("/")
            
            if clean_domain:
                return clean_domain

        return company_name.strip()

    def get_ad_intelligence(self, website_url: str = "", company_name: str = "") -> List[Dict[str, Any]]:
        """
        Fetches active ads directly via GoogleAdsService for quick testing/standalone usage.
        """
        # Lazy import inside method to completely prevent circular imports
        from app.service.google_ads_service import GoogleAdsService

        target_term = self._extract_domain_or_name(website_url=website_url, company_name=company_name)
        
        if not target_term:
            logger.warning("[GOOGLE ADS AGENT] Neither website_url nor company_name was provided.")
            return []

        service = GoogleAdsService()
        ads = service.fetch_active_ads(search_term=target_term)
        
        # Safely convert Pydantic models to JSON dictionaries
        return [ad.model_dump(mode="json") if hasattr(ad, "model_dump") else ad for ad in ads]

    # def analyze_ad_strategy(self, search_term: str, raw_ads: List[Dict[str, Any]],company_name: Optional[str] = None,) -> Dict[str, Any]:
    #     """
    #     Analyzes raw ad items to generate competitive insights.
    #     Called by GoogleAdsService.get_or_analyze_ads().
    #     """
    #     if not raw_ads:
    #         return {
    #             "ad_copy_strategy_gap": f"No active paid ad campaigns detected for '{search_term}'. They may rely purely on organic search or social media traffic.",
    #             "media_format_gap": "No creative formats (image/video) detected.",
    #             "positioning_summary": f"Minimal digital ad presence for '{search_term}'.",
    #             "recommendations": [
    #                 f"Launch targeted Google Search Ads capturing high-intent search keywords for {search_term}.",
    #                 "Build responsive search ads (RSAs) emphasizing USPs, pricing, or trial offers."
    #             ]
    #         }

    #     formats_found = list({ad.get("format", "unknown") for ad in raw_ads})
    #     render_types = list({ad.get("render_type", "text_card") for ad in raw_ads})
        
    #     has_video = "youtube_embed" in render_types or any("video" in f.lower() for f in formats_found)
    #     has_image = "image" in render_types or any("image" in f.lower() for f in formats_found)

    #     if has_video and has_image:
    #         media_gap = f"{search_term} utilizes a balanced mix of both image banner and video creative formats across Google Display/YouTube."
    #     elif has_video:
    #         media_gap = f"{search_term} heavily favors video campaigns, leaving display banner placements open for competitors."
    #     elif has_image:
    #         media_gap = f"{search_term} relies primarily on static/image ads. They currently lack video campaigns on YouTube/Google Display."
    #     else:
    #         media_gap = f"{search_term} primarily uses standard search/text ad copies without rich visual assets."

    #     snippets = [ad.get("headline_or_body", "") for ad in raw_ads if ad.get("headline_or_body")]
    #     combined_text = " | ".join(snippets[:5]) if snippets else "Generic promotion"

    #     ad_copy_gap = f"Analyzed {len(raw_ads)} active ad creative(s). Key messaging focus: '{combined_text[:150]}...'"
    #     positioning = f"Active market presence with primary ad formats: {', '.join(formats_found)}."

    #     recommendations = [
    #         f"Differentiate ad copy by targeting pain points missed in {search_term}'s headline messaging.",
    #         "Test video ads if competitor is only using image formats (or vice-versa).",
    #         "Optimize landing page conversions to outrank their domain on Google Search."
    #     ]

    #     return {
    #         "ad_copy_strategy_gap": ad_copy_gap,
    #         "media_format_gap": media_gap,
    #         "positioning_summary": positioning,
    #         "recommendations": recommendations
    #     }

    def analyze_ad_strategy(
        self,
        search_term: str,
        raw_ads: List[Dict[str, Any]],
        company_name: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        Analyzes raw ad items to generate competitive insights.
        Called by GoogleAdsService.get_or_analyze_ads().
 
        Tries an LLM-based analysis first (Gemini reasoning over structured
        facts extracted from the real ad data). Falls back to deterministic
        rule-based analysis if the LLM call fails, times out, or returns
        something that doesn't validate. Return shape is identical either
        way, so nothing downstream (service/routes/models/frontend) needs
        to change.
        """
 
        if not raw_ads:
            return {
                "ad_copy_strategy_gap": f"No active paid ad campaigns detected for '{search_term}'. They may rely purely on organic search or social media traffic.",
                "media_format_gap": "No creative formats (image/video) detected.",
                "positioning_summary": f"Minimal digital ad presence for '{search_term}'.",
                "recommendations": [
                    f"Launch targeted Google Search Ads capturing high-intent search keywords for {search_term}.",
                    "Build responsive search ads (RSAs) emphasizing USPs, pricing, or trial offers.",
                ],
            }
 
        facts = self._build_ad_facts(raw_ads)
        prompt = self._build_prompt(search_term, company_name, facts, len(raw_ads))
 
        llm_result = self._call_gemini(prompt)
 
        if llm_result is not None and self._validate_llm_result(llm_result):
            return llm_result
 
        logger.warning(
            "Gemini ad-strategy analysis unavailable or invalid for '%s'; "
            "falling back to rule-based analysis.",
            search_term,
        )
        return self._rule_based_fallback(search_term, raw_ads)
 
    # -------------------------------------------------------------
    # Fact extraction (real data only -- placeholders filtered out)
    # -------------------------------------------------------------
 
    def _build_ad_facts(self, raw_ads: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """
        Converts raw ad dicts into a compact, structured fact list for the
        prompt. Real snippets are kept; synthetic placeholder snippets
        (e.g. "TEXT ad campaign by X.com") are dropped and explicitly
        flagged as absent, so the LLM is never handed fabricated text
        disguised as real ad copy.
        """
 
        facts = []
 
        for ad in raw_ads[: self.MAX_FACT_ADS]:
            snippet = self._extract_real_snippet(ad)
 
            facts.append(
                {
                    "advertiser": ad.get("advertiser") or ad.get("advertiser_name"),
                    "format": ad.get("format"),
                    "render_type": ad.get("render_type"),
                    "first_shown": ad.get("first_shown"),
                    "last_shown": ad.get("last_shown"),
                    "snippet": snippet,
                    "has_real_snippet": snippet is not None,
                }
            )
 
        return facts
 
    def _extract_real_snippet(self, ad: Dict[str, Any]) -> Optional[str]:
        """
        Returns the ad's real creative text, or None if it's missing or
        is one of the synthetic placeholder strings the upstream service
        generates when SerpApi has no real copy to offer.
        """
 
        text = ad.get("headline_or_body")
 
        if not text or not text.strip():
            return None
 
        if self.PLACEHOLDER_SNIPPET_PATTERN.match(text.strip()):
            return None
 
        return text.strip()
 
    # -------------------------------------------------------------
    # Prompt construction
    # -------------------------------------------------------------
 
    def _build_prompt(
        self,
        search_term: str,
        company_name: Optional[str],
        facts: List[Dict[str, Any]],
        total_ads_count: int,
    ) -> str:
 
        facts_json = json.dumps(facts, indent=2, default=str)
        display_name = company_name or search_term
 
        return f"""You are a competitive intelligence analyst reviewing Google Ads
Transparency data for "{display_name}" (search term: "{search_term}").
 
You are given {total_ads_count} active ad(s) as structured facts below.
Each ad may or may not include a real creative snippet -- when
"has_real_snippet" is false, no real ad copy is available for that ad;
"snippet" will be null in that case.
 
FACTS (this is the ONLY information you may use):
{facts_json}
 
Rules:
1. Base your analysis strictly on the facts above. Do not invent ad copy,
   messaging themes, or claims that aren't directly supported by the data.
2. If none of the ads have a real snippet (has_real_snippet is false for
   all ads), do NOT fabricate messaging themes. Instead, for
   "ad_copy_strategy_gap" use language equivalent to: "The available
   Google Ads metadata does not expose the full creative text. This
   analysis is based on campaign formats, advertiser information,
   campaign timing and publicly available metadata."
3. If some ads have real snippets, you may reference them directly, but
   still note if a portion of ads lack real copy.
4. Base "media_format_gap" on the actual format/render_type distribution
   in the facts -- do not assume a format is present or absent unless
   the facts show it.
5. Base "positioning_summary" on formats, advertiser count, and timing
   (first_shown/last_shown) patterns actually present in the facts.
6. "recommendations" must be specific to what the facts show (e.g. only
   suggest testing video if video is genuinely absent from the facts).
   Provide 2-4 recommendations.
 
Respond with ONLY valid JSON, no markdown code fences, no commentary,
matching exactly this shape:
{{
  "ad_copy_strategy_gap": "string",
  "media_format_gap": "string",
  "positioning_summary": "string",
  "recommendations": ["string", "string"]
}}"""
 
    # -------------------------------------------------------------
    # Gemini call
    # -------------------------------------------------------------
 
    def _get_gemini_client(self):
        """
        Lazily creates and caches a Gemini client on the instance.
        Returns None if the SDK isn't installed or no API key is
        configured -- callers must handle that as a soft failure and
        fall back to rule-based analysis.
        """
 
        if self._gemini_client is not None:
            return self._gemini_client
 
        api_key = os.environ.get("GEMINI_API_KEY")
        if not api_key:
            logger.warning("GEMINI_API_KEY not set; Gemini analysis unavailable.")
            return None
 
        try:
            from google import genai
        except ImportError:
            logger.warning("google-genai package not installed; Gemini analysis unavailable.")
            return None
 
        try:
            self._gemini_client = genai.Client(api_key=api_key)
        except Exception:
            logger.exception("Failed to initialize Gemini client.")
            return None
 
        return self._gemini_client
 
    def _call_gemini(self, prompt: str) -> Optional[Dict[str, Any]]:
        """
        Calls Gemini with the built prompt and parses the JSON response.
        Returns None on ANY failure (missing client, network error,
        timeout, malformed JSON) so the caller falls back cleanly.
        """
 
        client = self._get_gemini_client()
        if client is None:
            return None
 
        model_name = os.environ.get("GEMINI_MODEL_NAME", "gemini-2.0-flash")
 
        try:
            response = client.models.generate_content(
                model=model_name,
                contents=prompt,
                config={
                    "response_mime_type": "application/json",
                    "temperature": 0.2,
                },
            )
        except Exception:
            logger.exception("Gemini API call failed.")
            return None
 
        raw_text = getattr(response, "text", None)
        if not raw_text:
            logger.warning("Gemini returned an empty response.")
            return None
 
        cleaned = raw_text.strip()
        if cleaned.startswith("```"):
            cleaned = re.sub(r"^```(?:json)?|```$", "", cleaned.strip(), flags=re.MULTILINE).strip()
 
        try:
            return json.loads(cleaned)
        except json.JSONDecodeError:
            logger.warning("Gemini response was not valid JSON: %.200s", cleaned)
            return None
 
    def _validate_llm_result(self, data: Dict[str, Any]) -> bool:
        """
        Confirms the LLM response has exactly the shape downstream code
        (routes, frontend, DB storage) already expects.
        """
 
        if not isinstance(data, dict):
            return False
 
        if not self.REQUIRED_RESPONSE_KEYS.issubset(data.keys()):
            return False
 
        for key in ("ad_copy_strategy_gap", "media_format_gap", "positioning_summary"):
            if not isinstance(data.get(key), str) or not data[key].strip():
                return False
 
        recommendations = data.get("recommendations")
        if not isinstance(recommendations, list) or not recommendations:
            return False
 
        if not all(isinstance(r, str) and r.strip() for r in recommendations):
            return False
 
        return True
 
    # -------------------------------------------------------------
    # Rule-based fallback (bug-fixed version of the original logic --
    # used ONLY when Gemini is unavailable or returns something invalid)
    # -------------------------------------------------------------
 
    def _rule_based_fallback(
        self, search_term: str, raw_ads: List[Dict[str, Any]]
    ) -> Dict[str, Any]:
 
        formats_found = list({ad.get("format", "unknown") for ad in raw_ads})
        render_types = list({ad.get("render_type", "text_card") for ad in raw_ads})
 
        has_video = "youtube_embed" in render_types or any(
            "video" in f.lower() for f in formats_found
        )
        has_image = "image" in render_types or any(
            "image" in f.lower() for f in formats_found
        )
 
        if has_video and has_image:
            media_gap = f"{search_term} utilizes a mix of both image and video creative formats across Google Display/YouTube."
        elif has_video:
            media_gap = f"{search_term} heavily favors video campaigns, leaving display banner placements open for competitors."
        elif has_image:
            media_gap = f"{search_term} relies primarily on static/image ads. They currently lack video campaigns on YouTube/Google Display."
        else:
            media_gap = f"{search_term} primarily uses standard search/text ad copies without rich visual assets."
 
        # Only ever use REAL snippets here -- this is the fix for the bug
        # that produced "TEXT ad campaign by brototype.com" style output.
        real_snippets = [
            s for s in (self._extract_real_snippet(ad) for ad in raw_ads) if s
        ]
 
        if real_snippets:
            combined = " | ".join(real_snippets[:5])
            ad_copy_gap = (
                f"Analyzed {len(raw_ads)} active ad creative(s). "
                f"Key messaging observed: {combined[:200]}"
            )
        else:
            ad_copy_gap = (
                "The available Google Ads metadata does not expose the full "
                "creative text. This analysis is based on campaign formats, "
                "advertiser information, campaign timing and publicly "
                "available metadata."
            )
 
        positioning = f"Active market presence with primary ad formats: {', '.join(formats_found)}."
 
        recommendations = [
            "Test video ads if the competitor is only using image/text formats, or vice-versa."
            if not (has_video and has_image)
            else "Differentiate through ad copy and landing page quality, since format coverage is already broad.",
            "Optimize landing page conversion to outrank their domain on Google Search.",
        ]
 
        return {
            "ad_copy_strategy_gap": ad_copy_gap,
            "media_format_gap": media_gap,
            "positioning_summary": positioning,
            "recommendations": recommendations,
        }
 