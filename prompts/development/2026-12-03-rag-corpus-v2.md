# RAG corpus v2: original instructions — 2026-12-03

Vedran's instructions to Claude Code on branch `feature/rag-corpus-v2`, in order and
verbatim. Nothing was redacted. Execution and results:
[evidence](../../evidence/tasks/rag-corpus-v2-2026-12-03.md).

1. Context:
   > Prodji kroz projekat. Ovaj projekat je radjen kao capstone projekat za kurs. Kurs smo zavrsili uspesno i vise ne moramo da pratimo pravila kursa. Medjutim, hocemo da finalizujemo projekat posto ima par nedostataka. Ono sto je moj deo, zajedno sa kolegom Milanom, jeste da updatujemo RAG. Ono sto bi uradili jeste da ubacimo chunking, embeddnig bazu i semanticko pretrazivanje koje bi trenutno trebalo da je ostavljeno LLM-u. A onda cemo evaluacijom da radimo na unapredjenju tog RAG-a. Btw, mislim da nemamo vise pristup gpt-6-luni koji smo imali ranije, ali to uvek moze da se zameni. Detalje projekta mozes da nadjes kroz projektne fajlove i commitove. Na projktu nas radi cetvoro.

2. Corpus download and repository move:
   > Okej, hajde najpre prosiri korpus. Skini fajlove koji su potrebni da se korpus prosiri. Takodje pomeri projekat u folder u kojem treba da bude.

3. Conversion and license rule:
   > Preskoči skenove, kreni sa konverzijom u markdown. Svakako cemo srpski kasnije da implementiramo. Da li su to ova dva dokumenta koje trebam da skinem rucno: [the two FFIEC catalog entries] Da li si napravio novu granu i radio ovo sve na njoj? Sve sto ima licencu nemoj da se commituje, vec neka stoji u .gitignore ili ne mora uopste da bude u projektu.

4. FFIEC conversion and manifest v2:
   > Skinuo sam FFIEC kao html i smestio ih u folder, pokreni konverziju za njih. Kada to zavrsis, obavezno napravi manifest v2 koji ce raditi ispravno nad novim korpusom.

5. Reviewer removal and switch to v2 (amendment, same day):
   > Izbacili smo recezente iz projekta. Stavi da aplikacija koristi v2 sada.

6. Licensed reference papers (2026-12-03):
   > Izbaci arXiv PDF iz gita i stavi ga u .gitignore.

7. Embedding index and hybrid search (2026-12-04), after asking for the next step:
   > Odlicno. Hajde onda implementiraj embedding ideks sa hibridnom pretragom nad v2. Kako to mislis da cu raditi RAG bez vektorske baze? Zar mi za OpenAI embedding API nije potreban placeni kljuc? Ja to nemam. Posto je ovo produkciona faza, mislim da je najbolje naci neki free embedding model sa Hugging Face-a. S obzirom da radimo na engleskom jeziku, tu postoji gomila dobrih modela. Koji bi ti preporucio za finansijske svrhe? Povecaj i potrebni budzet za model koliko mislis da je dovoljno za K=5 nadjenih chunkova.

8. Retrieval evaluation set and measurement (2026-12-04):
   > Napravi v2 evaluacioni skup i izmeri BM25, dense i hibrid (necemo cekati Milana). Na osnovu rezultata, razmislicemo o pragovima, K i izboru modela. Pre nego sto krenes sa pozivima, razmisli o tome koliko ce oni trajati posto koristim CPU (znam da AI modeli lokalno zahtevaju GPU za brze pokretanje). Ukoliko ce cekanje biti nenormalno veliko, nemoj da pokreces, vec cemo smisliti alternativu.
   > Za drugi LLM provajder koristio bih free Google modele. Alternativni IBM Granite English R2 definitivno stavi kao model koji cemo pokusati za poredjenje kada budes smatrao da za taj korak dodje vreme.
   > Da li hoces da kazes da ce pokretanje sistema na CPU svaki put da traje oko 23 minuta?
   > Dodaj slobodno embeddings, odonosno sentence-transformer i torch za CPU. Na zalost, radim na lap topu, pa nemam GPU.

9. Held-out run (2026-12-04):
   > Uzmi Qwen3 sa pragom 0,55 i pokreni held-out. Ne smemo dozvoliti promasaje kada pretraga nije nasla nista. Slobodno povecaj negativne upite kako bi smo uniformisali evaluaciju.

10. Report provider (2026-12-04):
   > Ubaci besplatni Google model kao provider za izveštaje
