# Návrh diplomovej práce (Thesis Proposal)

## Téma: Pokročilé metódy sémantickej analýzy a aspektovo-orientovaného sentimentu v českom mediálnom priestore

**Autor:** [Tvoje Meno]  
**Platforma:** Orange Data Mining (Python-based ecosystem)  
**Jazykové zameranie:** Čeština (vzhľadom na špecifiká slovanských jazykov)

---

## 1. Motivácia a problémová oblasť
Súčasné nástroje na vizuálne dolovanie dát (ako Orange Data Mining) ponúkajú základné metódy spracovania textu (NLP), ktoré sú však často limitované na anglický jazyk alebo na tradičné štatistické metódy (Bag of Words, LDA). Tieto metódy nedokážu plne zachytiť sémantický kontext a špecifiká češtiny (skloňovanie, časovanie, irónia). 

V oblasti analýzy médií je kľúčové nielen vedieť, *o čom* sa píše (Topic Modeling), ale aj *ako* sa píše o konkrétnych subjektoch (Sentiment Analysis). Klasický sentiment, ktorý hodnotí celý článok ako jeden celok, je v žurnalistike nedostatočný, pretože jeden text môže obsahovať pozitívne aj negatívne postoje k rôznym entitám súčasne.

## 2. Ciele práce

### A. Technické ciele (Implementácia)
Rozšíriť existujúci add-on **Orange3-Czech-Journals** o tri kľúčové moduly:
1.  **Sémantický Topic Modeling (BERTopic):** Implementácia widgetu využívajúceho Transformer modely (BERT) na identifikáciu tém na základe sémantických embeddingov namiesto čistej frekvencie slov.
2.  **Aspektovo-orientovaná analýza sentimentu (ABSA):** Vývoj widgetu, ktorý pomocou Named Entity Recognition (NER) identifikuje subjekty (osoby, firmy, štáty) a priradí sentiment priamo k týmto entitám.
3.  **Sémantické mapovanie (Article Landscape):** Vytvorenie interaktívnej 2D mapy článkov pomocou redukcie dimenzionality (UMAP/t-SNE) na vizualizáciu podobnosti a tematických zhlukov.

### B. Výskumné ciele (Analýza)
1.  **Komparácia modelov:** Porovnať presnosť a relevanciu tém získaných tradičným LDA (vstavaný v Orange) oproti navrhovanému sémantickému modelu (BERT) na českom datasete.
2.  **Jazyková špecifickosť:** Vyhodnotiť prínos natívnych českých jazykových modelov (napr. z HuggingFace/Seznam) oproti multilingválnym modelom.
3.  **Analýza mediálneho obrazu:** Aplikovať vyvinuté nástroje na reálne dáta z českých médií (iDNES, Seznam Zprávy, Novinky) a kvantifikovať rozdiely v reportovaní o vybraných politických subjektoch pomocou ABSA.

## 3. Metodológia a architektúra

### Použité technológie:
*   **Backend:** Python 3.12, `Orange3` framework.
*   **NLP knižnice:** `Sentence-Transformers` (pre embeddingy), `Stanza` alebo `SpaCy` (pre český NER a lematizáciu), `BERTopic`.
*   **Modely:** `paraphrase-multilingual-MiniLM-L12-v2` alebo špecifické české BERT modely.
*   **Vizualizácia:** `PyQt6` (pre GUI widgetov Orange), `Matplotlib/Plotly` pre grafické výstupy.

### Plánované widgety:
1.  `OWSemanticTopics`: Vstup: Corpus -> Výstup: Topics, Document-Topic probabilities.
2.  `OWAspectSentiment`: Vstup: Corpus -> Výstup: Tabuľka entít so sentiment skóre.
3.  `OWArticleMap`: Vstup: Corpus (Embeddings) -> Výstup: Interaktívny 2D Scatterplot.

## 4. Výskumné otázky (Research Questions)
*   **RQ1:** Do akej miery zlepšuje použitie sémantických embeddingov (BERT) koherenciu nájdených tém v českom jazyku v porovnaní s modelom LDA?
*   **RQ2:** Je možné dosiahnuť dostatočnú presnosť ABSA v českom jazyku bez potreby manuálne anotovaného trénovacieho datasetu (zero-shot/few-shot prístup)?
*   **RQ3:** Aké sú hlavné rozdiely v polarite (sentimente) voči kľúčovým politickým aktérom medzi mainstreamovými českými spravodajskými portálmi v období [X]?

## 5. Prínos práce
Práca prinesie prakticky použiteľný nástroj pre dátových analytikov a novinárov, ktorý im umožní vykonávať hĺbkovú analýzu českého mediálneho priestoru bez nutnosti písania kódu. Zároveň poskytne vedecké porovnanie moderných NLP architektúr v špecifickom kontexte českého jazyka v prostredí vizuálneho programovania.

---
**Dátum:** 5. apríl 2026
