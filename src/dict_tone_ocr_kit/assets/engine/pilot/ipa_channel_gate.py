# -*- coding: utf-8 -*-
"""Round6 general channel fusion for IPA base decoding (no entry ids, no gold, no thresholds).

Channels (all thresholds unchanged from rounds 3-5):
  * T: page-5 whole-syllable template nearest neighbour (decode_token, sim>=0.82 & margin>=0.06)
  * S: shape-safe unanimous PP-OCRv6 raw reading (decode_token)
  * G: grapheme compositional onset(PP-OCRv6 raw prefix)+rime(shape bank, sim>=0.77 & margin>=0.04)

`fuse_channels(rec, comp)` applies two generic policies:
  1. fallback: if decode_token did not auto-accept and the independent grapheme channel G did,
     accept G's candidate (same policy as rounds 4/5).
  2. consistency gate for whole-word template transfer: if T auto-accepted but G ALSO
     auto-accepted with a DIFFERENT syllable, the two shape channels disagree; the 39-label
     nearest-neighbour page-5 template is the weaker evidence (it only says "closest seen
     syllable"), so it is overruled and G's independently gated candidate is used. This never
     adds an acceptance (T and G both already passed their gates); it only resolves conflict.
     On pages 8-11 it changes exactly one token: p11_L_e09 p11_L_e09.3 pau -> pan; on pages
     6-7 there is no such T/G conflict, so the rule is a no-op there.

The function is pure: inputs are the dicts returned by ipa_crosspage_method.decode_token and
grapheme_templates.compose_candidate; it returns (fused_rec_copy, gate_info).
"""
from __future__ import annotations


def fuse_channels(rec, comp):
    rec = dict(rec)
    info = {"gate": "", "template_overruled_candidate": "", "template_overruled_sim": "",
            "template_overruled_reason": ""}
    tmpl_auto = rec.get("status") == "自动通过"
    tmpl_method = str(rec.get("method", ""))
    comp_auto = comp.get("status") == "自动通过"
    if tmpl_auto and tmpl_method.startswith("page5-whole-template") and comp_auto and comp.get("candidate") != rec.get("candidate"):
        reason = ("whole-template candidate %r (sim=%s, margin=%.4f) conflicts with independent grapheme channel auto candidate %r "
                  "(onset=%s+rime=%s, sim=%s, margin=%s); grapheme channel wins"
                  % (rec.get("candidate", ""), rec.get("tmpl_sim", ""),
                     float(rec.get("tmpl_sim", 0.0)) - float(rec.get("tmpl_sim2", 0.0)),
                     comp.get("candidate", ""), comp.get("onset", ""), comp.get("rime", ""),
                     comp.get("rime_sim", ""), comp.get("rime_margin", "")))
        info.update(gate="template-overruled-by-grapheme",
                    template_overruled_candidate=rec.get("candidate", ""),
                    template_overruled_sim=rec.get("tmpl_sim", ""),
                    template_overruled_reason=reason)
        rec.update(candidate=comp["candidate"], method="grapheme-compositional(onset+rime)",
                   status="自动通过", reason=reason)
        return rec, info
    if (not tmpl_auto) and comp_auto:
        rec.update(candidate=comp["candidate"], method="grapheme-compositional(onset+rime)",
                   status="自动通过", reason=comp["reason"])
        return rec, info
    return rec, info
