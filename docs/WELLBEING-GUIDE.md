# Wellbeing guidance for everything we build (adopted 25 Oct 2026)

This guide applies to every part of the project: the website, the Manager, the Wi-Fi, the forms and the kit.
It comes from research on how people react when the internet and phones go down in a disaster (summary and sources below).

## The main finding
In a disaster, most distress is not about losing the device. It is about **not knowing**: whether family is safe,
what is true, and what happens next. So the most important things this server does for people's wellbeing are:
1. **Helping them reach and hear from family** (Winlink welfare messages, and later a "safe here / looking for someone" board).
2. **Being the one place with information they can trust** (the Shelter Feed, kept current and honest).

Games, books and music matter too, but they come after those two.

## The five elements (Hobfoll et al., the standard evidence base for disaster mental health)
Every feature should support at least one, and never work against any:

| Element | What it means for this server |
|---|---|
| **Safety** (includes accurate information) | One trusted source of updates; post only what we know, show how old each update is; correct rumours; never alarm. |
| **Calming** | Plain, calm wording; predictable layouts; no flashing or alarming colours; calming tools (breathing, quiet activities). |
| **Self- and community efficacy** | Let people do things: send a message, find a form, volunteer for a task. Real tasks with real resources, not just encouragement. |
| **Connectedness** (strongest evidence) | Family contact first. Anything that helps people reach, find or hear from loved ones gets top priority. |
| **Hope** | Practical next steps (assistance, documents, insurance); realistic, achievable goals; recovery stories. |

## Design rules that follow
- **Family contact first.** Welfare messages and reunification features come before everything else in priority, testing and uptime.
- **One trusted voice.** The Shelter Feed is the single source of shelter information. Never guess or spin.
  Post only what we know. Don't promise update times or keep a "what we don't know" list: it goes stale and puts
  a burden on volunteers (25 Oct). Instead the page does the honesty automatically: every post shows how old it is
  ("posted 2 hours ago") and posts can have an optional "Show until" time. Standing information (meals, showers, quiet hours)
  is kept apart from news in the Shelter info box. (Rejected 25 Oct: fading old posts, a "still true" button, a fixed "ask at the radio desk" line.)
- **Set expectations up front.** Tell people early that "No internet" on their phone is expected here, and what does work.
  Confusion is stressful; a clear menu is calming.
- **Plain, calm language** at about an 8th-grade reading level. No jargon, no blame, no alarm. Error messages say what to do next
  (example: the form says "You do not need to send it again", not "Pat FAILED").
- **Every age group:**
  - *Young children*: routines and familiar comfort. Screens can calm in the moment but should not be the main soother
    (research links calming preschoolers with devices to more anger later). Offer non-screen activities too (printables, stories).
  - *School-age*: simple words for feelings; play, drawing, music, reading, games.
  - *Teens*: respect (talk adult-to-adult); real roles; contact with friends matters most to them.
  - *Adults*: practical next steps; emotions in waves are normal; small, doable steps.
  - *Older adults*: large clear text, audio, captions; confusion may come from hearing, vision, sleep or medicine, not decline.
  - *Autistic and sensory-sensitive people*: quiet, predictable, low-stimulation options; their device may be how they calm or communicate.
- **Colour (review 25 Oct 2026):** readable beats "calming hue". Text at least 4.5:1 contrast. Public pages use the
  info site's teal, navy, grey and amber; a box to fix is amber, not red. Red on public pages only where it is a
  convention ("LIVE now", card suits). In the Manager, red still means a real problem for operators. Never colour alone:
  every colour also has words. (Evidence that red itself causes stress is weak: Steele 2021.)
- **Accessibility always:** works on old phones (simple version), large text, captions, Spanish for key pages.
- **Privacy and dignity:** anything about people (who is here, who is looking for whom) is opt-in, minimal, and removable by an admin.
- **Calm by default in the Wi-Fi and pop-ups:** never trap or frighten people; 911 must always be reachable where Wi-Fi calling is offered.
- **Pages support people, they don't replace them.** The server supports Psychological First Aid but cannot check in on someone.
  The volunteer handbook must say who to call when someone is in real distress, and include volunteer self-care.
- **Measure what helps.** Use anonymous page-use counts after drills and events to see what people actually use.

## Checklist for any new feature
1. Which of the five elements does it support? Does it work against any?
2. Does it help people reach family or get trustworthy information? If so, it is high priority.
3. Is the wording calm, plain and clear about what to do next?
4. Does it work for a child, a teen, an older adult and someone with sensory needs (or offer them an alternative)?
5. Does it work on an old phone, in large text, and (for key pages) in Spanish?
6. Does it keep personal information minimal, opt-in and removable?

## Research summary (25 Oct 2026)
- Connectedness has the strongest evidence of the five elements; rumours and incomplete information raise distress ("pressure-cooker" effect);
  limit news exposure; give people roles (Hobfoll et al. 2007).
- After the 2009 Black Saturday bushfires, over half of survivors were separated from close family; separation with uncertainty
  (stress about 8 of 10) predicted PTSD, depression and distress 3–4 years later. Reunification services should start early
  and work without power or phones (Richardson et al.).
- Puerto Rico after Hurricane María: most adults reported communication outages and fear for family; service losses were linked
  to depression and anxiety, and each extra hardship raised the odds of distress.
- LA fires 2025: evacuees' main problem was out-of-date, conflicting or unreliable information; misinformation fills information vacuums.
- A social media outage measurably raised anxiety about being without a phone, more so in people who sleep poorly (Clocks & Sleep, 2022).
- Cutting smartphone use to 2 hours a day for 3 weeks improved depression, stress, sleep and well-being in young adults (BMC Medicine, 2025).
- Using devices to calm preschoolers predicted more anger and less self-control a year later (Frontiers, 2024).
- Digital exclusion in older adults is linked to loneliness and depression (meta-analysis, 2025).
- Psychological First Aid (NCTSN): age-specific reactions and responses; child-friendly spaces; routines; reunite children with caregivers early.
- Shelters with sensory items, kits or quiet rooms may reduce anxiety for autistic people (National Mass Care Strategy).

Sources: Hobfoll et al. 2007 (https://haruv.org.il/wp-content/uploads/2020/04/Hobfoll-et-al-2009.pdf) ·
Richardson et al. (https://mspgh.unimelb.edu.au/__data/assets/pdf_file/0004/2980228/Richardson-et-al-Separation-and-reunification.pdf) ·
Hurricane María study (https://link.springer.com/article/10.1007/s00127-022-02355-2) ·
NCTSN PFA guide (https://www.nctsn.org/sites/default/files/resources/pfa_field_operations_guide.pdf) ·
WUSF on LA fires (https://www.wusf.org/2025-01-15/la-area-fire-victims-search-for-information-sources-they-can-trust) ·
Clocks & Sleep 2022 (https://doi.org/10.3390/clockssleep4040040) ·
BMC Medicine 2025 (https://doaj.org/article/8b93a4f66b87403db91c76577cc4e177) ·
Frontiers 2024 (https://www.frontiersin.org/articles/10.3389/frcha.2024.1276154/full) ·
Older adults meta-analysis (https://pubmed.ncbi.nlm.nih.gov/41578462/) ·
National Mass Care Strategy, sensory items (https://nationalmasscarestrategy.org/sheltering-sensory-items/)
