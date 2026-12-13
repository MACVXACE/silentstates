"""7-1-7 early response actions (ERA) from a row's action_text: the deterministic `rules` arm (A9/A10). $0.

    classify_rules(action_text) -> 7 dicts {action_id, status, evidence_span}

Labels follow PREREG K3: `evidenced_in_text` / `not_evidenced`, judged from action_text only. `not_evidenced` means
the bulletin text does not mention the action, not that it did not happen. The evidence_span is a verbatim slice of
action_text (<= 200 chars, the schema maxLength), so it is always an exact substring.

The keyword lists implement the K3 label definitions in ground_truth/ANNOTATION_GUIDE.md ("Evidence that counts"),
checked against the 7-1-7 Assessment Tool v.2 action names, the golden WB Nipah row and non-held-out rows only.
Standard library only.
"""
import re

ERA_IDS = ["ERA1_investigate_or_deploy", "ERA2_epi_analysis_risk_assessment", "ERA3_lab_confirmation",
           "ERA4_case_mgmt_ipc", "ERA5_community_countermeasures", "ERA6_risk_comm_engagement",
           "ERA7_coordination_mechanism"]

# Action names as printed in the 7-1-7 Assessment Tool v.2 (table 1, rows 5-11), in ERA_IDS order.
ERA_NAMES = ["Initiate investigation or deploy investigation/response team",
             "Conduct epidemiologic analysis and initial risk assessment",
             "Obtain laboratory confirmation of the outbreak etiology",
             "Initiate appropriate case management and infection prevention and control (IPC) measures in health "
             "facilities",
             "Initiate appropriate public health countermeasures in affected communities",
             "Initiate appropriate risk communication and community engagement activities",
             "Establish a coordination mechanism"]

RULES = {
    "ERA1_investigate_or_deploy": r"\bRRTs?\b|rapid response team|investigat|team visited|deployed|"
                                  r"house[- ]to[- ]house|door[- ]to[- ]door|active (?:case )?search|case search|"
                                  r"active surveillance|contact tracing",
    "ERA2_epi_analysis_risk_assessment": r"line[- ]?list|epi(?:demic|demiological)? curve|risk assessment|"
                                         r"epidemiological analysis|attack rate|spot map|"
                                         r"source (?:of (?:the )?(?:infection|outbreak) )?(?:was )?identified",
    "ERA3_lab_confirmation": r"\bsamples?\b|\bswabs?\b|\btested\b|\bpositive\b|\bnegative\b|\bconfirmed\b|"
                             r"\bisolated\b|\bculture\b|ELISA|RT-?PCR",
    "ERA4_case_mgmt_ipc": r"\btreated\b|\btreatment\b|\badmitted\b|hospitali[sz]|case management|\breferred\b|"
                          r"\bIPC\b|infection (?:prevention|control)|health camp|medical camp|isolation ward|"
                          r"(?:home|kept in) isolation|isolated (?:at|in)\b",
    "ERA5_community_countermeasures": r"chlorin|halazone|bleaching|disinfect|fogging|larvicid|anti[- ]?larval|"
                                      r"source reduction|spraying|\bIRS\b|vaccination (?:was|were|drive|campaign|done)|"
                                      r"\bvaccinated\b|immuni[sz]ation (?:drive|campaign)|prophylaxis|quarantin|"
                                      r"distributed|culling|\bclosed\b|disconnected|"
                                      r"vector control (?:activities|measures) (?:were|was) (?:done|undertaken|carried|"
                                      r"conducted|taken)",
    "ERA6_risk_comm_engagement": r"health education|awareness|\bIEC\b|counsel|sensiti[sz]|community engagement|"
                                 r"risk communication|community meetings?",
    "ERA7_coordination_mechanism": r"coordinat|\bcommittee\b|\bjoint\b|inter-?sectoral|multi-?sectoral|one health|"
                                   r"task force|control room|veterinary|animal husbandry",
}
_COMPILED = {k: re.compile(v, re.I) for k, v in RULES.items()}
SPAN_MAX = 200


def sentence_span(text, start, end, max_len=SPAN_MAX):
    """Verbatim slice of text: the sentence around [start, end), cut to max_len chars around the match."""
    s = text.rfind(". ", 0, start)
    s = 0 if s < 0 else s + 2
    e = text.find(". ", end)
    e = len(text) if e < 0 else e + 1
    if e - s > max_len:
        s = max(s, min(start - 40, e - max_len))
        e = min(e, s + max_len)
    return text[s:e].strip()


def classify_rules(action_text):
    text = action_text or ""
    out = []
    for era in ERA_IDS:
        m = _COMPILED[era].search(text)
        out.append({"action_id": era, "status": "evidenced_in_text" if m else "not_evidenced",
                    "evidence_span": sentence_span(text, m.start(), m.end()) if m else None})
    return out
