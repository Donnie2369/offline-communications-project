"""Destination routing for RRI welfare radiograms.

Everything here answers one question: given what the sender told us about the
addressee, where does the message go?  Three answers come out of it --

  * ``nts``    the NTS routing target that goes in the BPQ ``ST`` line,
               e.g. ``NTSWA``.  This is what actually routes the message.
  * ``region`` the RRI liaison region, e.g. ``RRI-Region7``, or None.  Not used
               for routing (BPQ does that per message off the NTS target); it is
               what batch files are grouped and named by, and the fallback if a
               batch ever has to travel via a Winlink liaison instead.  A few
               destinations have none, and route perfectly well without one.
  * ``zip``    a normalised postal code.

A destination we cannot place is never guessed at: it is returned with
``routable = False`` and the caller parks the message for a human to look at.
"""

from typing import Dict, List, Optional
import re


# --- RRI liaison regions -------------------------------------------------
#
# Taken from the region list in the RRI Welfare Radiogram template.  Quebec is
# listed there as "PQ"; the template's own postal-code lookup calls it "QC", so
# both spellings are accepted and normalised to QC.

REGIONS = {
    'RRI-Region1':  ['CT', 'MA', 'ME', 'NH', 'RI', 'VT'],
    'RRI-Region2':  ['NJ', 'NY'],
    'RRI-Region3':  ['DC', 'DE', 'MD', 'PA'],
    'RRI-Region4':  ['FL', 'GA', 'NC', 'SC', 'VA', 'VI'],
    'RRI-Region5':  ['AL', 'AR', 'LA', 'MS', 'OK', 'TN', 'TX'],
    'RRI-Region6':  ['CA', 'NV'],
    'RRI-Region7':  ['AK', 'ID', 'MT', 'OR', 'WA', 'AB', 'BC'],
    'RRI-Region8':  ['MI', 'OH', 'WV'],
    'RRI-Region9':  ['IL', 'IN', 'KY', 'WI'],
    'RRI-Region10': ['IA', 'KS', 'MN', 'MO', 'ND', 'NE', 'SD', 'MB', 'SK'],
    'RRI-Region11': ['NB', 'NS', 'ON', 'QC'],
    'RRI-Region12': ['AZ', 'CO', 'NM', 'UT', 'WY'],
    'RRI-RegionHI': ['HI'],
    'RRI-RegionPR': ['PR'],
}

STATE_TO_REGION: Dict[str, str] = {
    state: region for region, states in REGIONS.items() for state in states
}

# Canadian provinces and territories the region list does not cover.  They still
# route: RRI confirmed the address is built from the two-letter province code, so
# NTSYT is as good an address as NTSON.  What they lack is a liaison region to
# name their batch file's folder, which the NTS target stands in for.
UNASSIGNED_PROVINCES = ['NL', 'NT', 'NU', 'PE', 'YT']

US_STATES = set(
    s for r, states in REGIONS.items() for s in states
    if r not in ('RRI-Region11',) and s not in ('AB', 'BC', 'MB', 'SK')
)
CA_PROVINCES = set(['AB', 'BC', 'MB', 'NB', 'NL', 'NS', 'NT', 'NU',
                    'ON', 'PE', 'QC', 'SK', 'YT'])

KNOWN_STATES = US_STATES | CA_PROVINCES


# --- Fallback postal codes ----------------------------------------------
#
# A welfare message is filed by someone who has just been through a disaster,
# often from memory.  The postal code is the field they are least likely to
# know, so when it is missing we fall back to the state capital -- the same
# list the RRI template offers behind its "if not known, select from list"
# link.  That gets the message to the right state, where a delivering station
# can finish the job from the name, city and phone number.

CAPITAL_POSTCODE = {
    'AL': '36101', 'AK': '99801', 'AZ': '85001', 'AR': '72201', 'CA': '94203',
    'CO': '80201', 'CT': '06101', 'DE': '19901', 'DC': '20001', 'FL': '32301',
    'GA': '30301', 'HI': '96801', 'ID': '83701', 'IL': '62701', 'IN': '46201',
    'IA': '50301', 'KS': '66601', 'KY': '40601', 'LA': '70801', 'ME': '04330',
    'MD': '21401', 'MA': '02108', 'MI': '48901', 'MN': '55101', 'MS': '39201',
    'MO': '65101', 'MT': '59601', 'NE': '68501', 'NV': '89701', 'NH': '03301',
    'NJ': '08601', 'NM': '87501', 'NY': '12201', 'NC': '27601', 'ND': '58501',
    'OH': '43201', 'OK': '73101', 'OR': '97301', 'PA': '17101', 'PR': '00901',
    'RI': '02901', 'SC': '29201', 'SD': '57501', 'TN': '37201', 'TX': '73301',
    'UT': '84101', 'VT': '05601', 'VA': '23218', 'WA': '98501', 'WV': '25301',
    'WI': '53701', 'WY': '82001',
    'AB': 'T5K2C3', 'BC': 'V8V1X4', 'MB': 'R3C1V8', 'NB': 'E3B5H1',
    'NL': 'A1C5T7', 'NT': 'X1A2L9', 'NS': 'B3J2L6', 'NU': 'X0A0H0',
    'ON': 'K1A0A9', 'PE': 'C1A7M4', 'QC': 'G1R2J6', 'SK': 'S4P3Y2',
    'YT': 'Y1A1C3',
}

_CA_POSTCODE = re.compile(r'^[A-Z]\d[A-Z]\d[A-Z]\d$')

# --- names for the intake form --------------------------------------------
#
# The form asks a member of the public, not a traffic handler, so the dropdown
# reads "Massachusetts (MA)" rather than "MA". The list it offers is built from
# the routing table below, so the two cannot drift apart.

STATE_NAMES = {
    'AL': 'Alabama', 'AK': 'Alaska', 'AZ': 'Arizona', 'AR': 'Arkansas',
    'CA': 'California', 'CO': 'Colorado', 'CT': 'Connecticut', 'DE': 'Delaware',
    'DC': 'District of Columbia', 'FL': 'Florida', 'GA': 'Georgia', 'HI': 'Hawaii',
    'ID': 'Idaho', 'IL': 'Illinois', 'IN': 'Indiana', 'IA': 'Iowa', 'KS': 'Kansas',
    'KY': 'Kentucky', 'LA': 'Louisiana', 'ME': 'Maine', 'MD': 'Maryland',
    'MA': 'Massachusetts', 'MI': 'Michigan', 'MN': 'Minnesota', 'MS': 'Mississippi',
    'MO': 'Missouri', 'MT': 'Montana', 'NE': 'Nebraska', 'NV': 'Nevada',
    'NH': 'New Hampshire', 'NJ': 'New Jersey', 'NM': 'New Mexico', 'NY': 'New York',
    'NC': 'North Carolina', 'ND': 'North Dakota', 'OH': 'Ohio', 'OK': 'Oklahoma',
    'OR': 'Oregon', 'PA': 'Pennsylvania', 'PR': 'Puerto Rico', 'RI': 'Rhode Island',
    'SC': 'South Carolina', 'SD': 'South Dakota', 'TN': 'Tennessee', 'TX': 'Texas',
    'UT': 'Utah', 'VT': 'Vermont', 'VA': 'Virginia', 'VI': 'U.S. Virgin Islands',
    'WA': 'Washington', 'WV': 'West Virginia', 'WI': 'Wisconsin', 'WY': 'Wyoming',
    'AB': 'Alberta', 'BC': 'British Columbia', 'MB': 'Manitoba', 'NB': 'New Brunswick',
    'NL': 'Newfoundland and Labrador', 'NS': 'Nova Scotia', 'NT': 'Northwest Territories',
    'NU': 'Nunavut', 'ON': 'Ontario', 'PE': 'Prince Edward Island', 'QC': 'Quebec',
    'SK': 'Saskatchewan', 'YT': 'Yukon',
}


def state_options() -> List[Dict[str, object]]:
    """The destinations the intake form offers, grouped for a dropdown.

    Built from the routing table, so a state can never be offered that the
    router does not know. Each option carries where a message to it will go,
    which the form shows as the sender picks: the state decides both the NTS
    address in the ``ST`` line and the region folder the batch lands in.

    A destination with no RRI region is offered like any other: it is addressed
    from its province code and its batch file is filed under that NTS target
    instead of a region folder.
    """
    groups = []
    for label, codes in (('United States', US_STATES), ('Canada', CA_PROVINCES)):
        options = []
        for code in sorted(codes, key=lambda c: STATE_NAMES.get(c, c)):
            region = region_of(code)
            options.append({
                'code': code,
                'name': STATE_NAMES.get(code, code),
                'region': region,
                'nts': f'NTS{code}',
                'routable': True,
            })
        groups.append({'label': label, 'options': options})
    return groups


def region_of(state: str) -> Optional[str]:
    """The RRI liaison address for a state, from the installed RRI Welfare Radiogram form.

    The form's own table decides (2026-10-20), so a forms update that moves a state moves it
    here too.  Our STATE_TO_REGION copy is used only when the form cannot be read at all.
    """
    try:
        import rri_regions
        tab = rri_regions.current()
        code = (state or '').strip().upper()
        code = rri_regions.ALIASES.get(code, code)
        row = next((r for r in tab['rows'] if code in r['states']), None)
        return row['address'] if row else None
    except Exception:
        return STATE_TO_REGION.get(state)


def normalise_state(raw: str) -> str:
    """Upper-case a state/province code and fold the PQ/QC spelling of Quebec."""
    state = (raw or '').strip().upper()
    return 'QC' if state == 'PQ' else state


def normalise_postcode(raw: str, state: str) -> Optional[str]:
    """Return a routable postal code, or None if the input cannot be one.

    US codes are cut back to five digits (ZIP+4 loses its +4, which the
    radiogram format has no room for anyway).  Canadian codes are stripped of
    spaces and validated as A1A1A1.  Anything else is rejected rather than
    mangled -- the previous batch creator ran ``replace(/\\D/g,'')`` over every
    postal code, which turned "S4P3Y2" into "432" and then refused it.
    """
    code = re.sub(r'[\s-]', '', (raw or '')).upper()
    if not code:
        return None
    if state in CA_PROVINCES:
        return code if _CA_POSTCODE.match(code) else None
    digits = re.sub(r'\D', '', code)
    return digits[:5] if len(digits) >= 5 else None


def resolve(zip_raw: str, state_raw: str) -> Dict[str, object]:
    """Work out where a message addressed to this state/postcode should go.

    Returns a dict with ``state``, ``zip``, ``nts``, ``region``, ``country``,
    ``routable`` and, when not routable, a ``reason`` fit to show an operator.
    """
    state = normalise_state(state_raw)
    result: Dict[str, object] = {
        'state': state,
        'zip': None,
        'nts': None,
        'region': None,
        'country': 'CA' if state in CA_PROVINCES else 'US',
        'routable': False,
        'reason': None,
        'zip_assumed': False,
    }

    if not state:
        result['reason'] = 'No state or province given.'
        return result
    if state not in KNOWN_STATES:
        result['reason'] = f'"{state}" is not a recognised state or province code.'
        return result

    postcode = normalise_postcode(zip_raw, state)
    if postcode is None:
        postcode = CAPITAL_POSTCODE.get(state)
        result['zip_assumed'] = True
        if postcode is None:
            result['reason'] = f'No postal code given and no fallback known for {state}.'
            return result
    result['zip'] = postcode

    # The address comes from the two-letter state or province code, so a
    # destination with no liaison region still routes; the region only names the
    # folder its batch file lands in.
    result['region'] = region_of(state)
    result['nts'] = f'NTS{state}'
    result['routable'] = True
    return result
