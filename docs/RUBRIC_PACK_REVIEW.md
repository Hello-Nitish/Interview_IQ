# Rubric pack review (2026-12-10)

**This is an AI review, not a practitioner's.** All three packs stay marked as drafts until someone who hires for the role signs them off. The packs are checklists of what to probe; they carry no weights and score nobody.

## Fixed

Everyday words selected the wrong pack: a cloud data engineer job got clinical research (`GCP`, `protocol`, `data management`), an HR job got corporate law and a security job got finance. Those words now count only beside a word specific to the field.

## For the reviewer

| Pack | Gap | Suggested change | Reviewer's verdict |
|---|---|---|---|
| Clinical research | Detects regulatory affairs and biostatistics, but no question covers submissions or statistics | Add a dimension for each, or stop detecting those roles | |
| Clinical research | Nothing on corrective and preventive action | Add: "Tell me about a corrective action you set up. How did you know it worked?" | |
| Clinical research | Safety timelines are mentioned but not asked | Add: "A serious adverse event reaches you on Friday evening. What happens, and by when?" | |
| Corporate law | Nothing on negotiation or advising the business | Add: "Tell me about a point you conceded in a negotiation, and why." | |
| Corporate law | Detects litigation and intellectual property, but the questions are about transactions | Split them out, or stop detecting those roles | |
| Finance | Detects audit, IFRS, GAAP and treasury, but an auditor is asked how to value a company | Give accounting and audit their own pack | |
| Finance | No question on explaining results to people outside finance | Add: "Explain your last model's result to someone who does not read spreadsheets." | |
| All | No question says what a weak answer looks like | Add one line of warning signs per dimension | |

There is no pack for software, data or HR roles. Those get no checklist.

## Resume test with known contents

Six synthetic resumes (right sidebar, Indian fresher layout, scanned page, Word table, two pages) went through the app offline.

- **Fixed:** a year range read as a phone number; a skill "R" taken from a father's initial; a scanned page losing its skills and name because the spaces between words were lost; "Academic Qualifications" not recognised as education.
- **Still wrong:** on the scanned page, OCR joins words ("LumenRetail", "MBAinHumanResources"), so that employer and the education entry are not recognised.
- **Not covered:** real resumes, and Gemini's reading of them.
