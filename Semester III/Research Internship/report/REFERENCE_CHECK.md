# Reference check for the report

Every entry in `references.tex` (made by `make_references.py`) was compared with the publisher record or the arXiv listing on 2026-12-06.

| Kind | How it was checked | Entries |
|---|---|---|
| Journal and conference papers with a DOI | Crossref record read through the API: title, authors, journal, volume, issue, pages, year | Procházka 2024, Gupta 2023, Novák 2025, Panjavarnam 2025, Mayne 2000, García 1989, Köhler 2021, Lee 2010, Arnström 2022, Barber 2023, Angelopoulos 2023, Mitsuyasu 1975, Clopper 1934, McNemar 1947, Efron 1979, Wilcoxon 1945, Rockafellar 2000 |
| Preprints | arXiv API record read: title, authors, date, number | Stephenson 2024, Novák 2024, Stephenson 2026, Schitz 2026, Li 2026, Prachand 2026, WaveLander 2026, Gibbs 2021, Zaffran 2022, Dixit 2022, Zhou 2024, Cherenson 2026, Eom 2026 |
| Books | Crossref record for the book (title, year, DOI) | Vovk 2005, Fossen 2011 |
| Not machine-checkable | Book or report without a DOI; bibliographic details from the original publication data | Box, Jenkins and Reinsel 2008; Hasselmann et al. 1973 |

Corrections found by the check:

- The DOI of the dual active-set solver of Arnström et al. in a first draft of the list pointed to another paper. The correct DOI is 10.1109/TAC.2022.3176430 (volume 67, number 8, pages 4362 to 4369).
- The Tech Project thesis (`Tech Project Internship/thesis/main1.tex`, entry `panjavarnam2025`) lists the authors of the review of Panjavarnam et al. as "R. Panjavarnam, S. K. Gupta and M. Kothari" and issue number 7. The Crossref record gives K. Panjavarnam, Z. H. Ismail, C. H. H. Tang, K. Sekiguchi and G. G. Casas, issue 1 of 2025. Crossref and OpenAlex agree on these details (the publisher page could not be read, and the paper itself was not opened). This report uses them, and the entry in the Tech Project thesis was corrected on 2026-12-06. The same wrong entry is still in the Semester I and Semester II reports, which were not changed.

The arXiv papers of 2026 were checked for title, authors and date only; their full text was not read at that check (see Chapter 2).

Added on 2026-12-08:

| Entry | How the record was checked | How much of the paper was read |
|---|---|---|
| de Paula et al. 2026, de Paula et al. 2027, Abdelkhalek and Bayezit 2026, Tamuly et al. 2026 | Crossref record: title, authors, journal, volume, pages or article number, year | Abstract only |
| Qin, Ye and Wan 2026 | No DOI and no Crossref record; details taken from the paper itself | In full |
| Huriot, Tabbara and Sibai 2026 | Title, authors, date and number taken from the arXiv copy of the paper | In full |
| Stephenson et al., now cited as the ICUAS 2025 paper | Crossref record: title, authors, pages, DOI | arXiv version, in full |
| Dixit et al., now cited as the 2023 conference paper | Publisher page of PMLR volume 211: title, authors, pages | arXiv version, in part |

Chapter 2 was also checked on 2026-12-08 against the arXiv copies of Stephenson and Greeff, Schitz et al., Li et al. and Prachand et al.
One statement was corrected: Prachand et al. name the use of forecast uncertainty as future work, not as a limitation.

Further reading on 2026-12-09:

| Entry | How much of the paper was read |
|---|---|
| de Paula et al. 2027 | In full |
| de Paula et al. 2026 | Method, test setup, results and conclusions, in the author manuscript |
| Tamuly et al. 2026, WaveLander 2026, Cherenson 2026, Eom 2026, Zhou 2024 | The parts that chapter 2 relies on |
| Hendrick and Horn 2024 (new) | Prediction, results and conclusions read in the published article, received later the same day |
| Abdelkhalek and Bayezit 2026 | Abstract, introduction, guidance method, results and conclusion; the estimator mathematics only skimmed |

Chapter 2 was corrected for WaveLander, which uses no explicit prediction of the platform motion. A passage in the discussion of chapter 5
relates the result to that of de Paula et al.
