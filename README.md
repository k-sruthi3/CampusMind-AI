# CampusMind AI

CampusMind AI helps students find campus opportunities they qualify for, check deadlines and ask questions about the original notice. Staff can review extracted details, possible duplicates and conflicting updates before publishing.

**[Try the interactive demo](https://huggingface.co/spaces/24b05a1210/CampusMindAI)** · [Explore the AI modules](src/) · [See evaluation results](#evaluation)

**Try this in 30 seconds.** With the IT profile selected, open **Python Internship** and ask Lumi for the deadline. Switch to ECE and see why **Robotics Workshop** moves to first place. The workshop accepts ECE and EEE students, while the internship accepts CSE and IT students.

[![CampusMind AI demo showing the IT profile, ranked opportunities and Lumi's Python Internship questions](docs/images/campusmind-demo.webp)](https://huggingface.co/spaces/24b05a1210/CampusMindAI)

The public demo uses three fictional notices, two sample profiles and precomputed model outputs. The full Django application runs locally with MySQL, student accounts, staff review and live inference.

## How a notice reaches a student

1. **Staff review.** Staff can compare text extracted from a PDF with an existing announcement. The system suggests a category and extracts details such as minimum CGPA, eligible branches, stipend and deadline.
2. **Update detection.** The system compares sentence embeddings to find related notices. Field comparisons flag changes such as a shortened deadline or a conflicting CGPA requirement for review.
3. **Personalized discovery.** Students browse published notices, save opportunities and receive notifications. Recommendations use eligibility criteria and profile preferences to rank opportunities.
4. **Source-based answers.** Lumi answers questions about a named announcement. It uses structured fields when possible and retrieves relevant text for other questions. It can withhold an answer when evidence conflicts or the title is ambiguous.

Synthetic notices stay out of the live student board. Staff can use preview mode to explore examples.

## Architecture

```mermaid
flowchart TD
    A[Staff and PDF uploads] --> B[Django admin]
    B --> C[Classification and field extraction]
    C --> D[Duplicate and conflict checks]
    D --> E[Staff review]
    E --> F[(MySQL)]
    F --> G[Published notices]
    G --> H[Student board and notifications]
    G --> I[Recommendation engine]
    J[Student profile] --> I
    G --> K[Retrieval and source checks]
    K --> L[Lumi answers]
```

| Component | Implementation |
| --- | --- |
| Web application | Python, Django, MySQL, HTML, CSS and JavaScript |
| [Classification](src/classifier.py) | Word and character TF-IDF features combined with MiniLM embeddings and a linear SVM |
| [PDF processing](src/pdf_processor.py) and [field extraction](src/information_extractor.py) | PyMuPDF, spaCy and regular expressions |
| [Semantic matching](src/semantic_detector.py) and [change detection](src/contradiction_detector.py) | 384-dimensional MiniLM embeddings, cosine similarity and field-level rules |
| [Recommendations](src/recommender.py) | Eligibility checks, deadlines and profile-based scoring |
| [Retrieval-augmented generation](src/rag_assistant.py) | Sentence Transformers, FAISS, FLAN-T5-Small and PyTorch |

## Evaluation

The hybrid classifier trains on 64 synthetic notices, eight per category. Training uses titles and descriptions. Both exploratory evaluations below used **headlines only**, with two examples per category in each set.

| Headline set | Classifier | Correct | Accuracy | Macro F1 |
| --- | --- | ---: | ---: | ---: |
| [Public validation](data/phase15/public_headlines_validation.csv) | Word TF-IDF SVM | 10/16 | 62.50% | 0.5500 |
| Public validation | Hybrid SVM | 13/16 | 81.25% | 0.7583 |
| Additional cross-campus sample | Previous classifier | 11/16 | 68.75% | 0.6583 |
| Additional cross-campus sample | Hybrid SVM | 14/16 | 87.50% | 0.8667 |

On the public set, the hybrid model classified three more headlines correctly. It still missed both Academic headlines. For example, it classified a semester timetable as Examination. Each headline changes accuracy by 6.25 percentage points, so these small samples cannot establish performance across institutions or full notices.

The training command below reproduces the public-set evaluation. The additional cross-campus run is reported separately and its inputs are outside this repository.

**Automated tests.** The local Django suite passed 139 tests at commit [75150b4](https://github.com/k-sruthi3/CampusMind-AI/commit/75150b4), including tests for document access, recommendations, chat, free-text extraction and hybrid classification. These checks cover software behavior. Model accuracy is evaluated separately above.

<details>
<summary>Earlier notebook experiments</summary>

The first 32 synthetic examples supported comparisons of Naive Bayes, logistic regression, SVM, random forest and K-nearest neighbors. Across 18 tuning configurations, the best cross-validation macro F1 was 0.7292. On the original eight-example split, the baseline scored 50% accuracy and the tuned model scored 25%. The small split made results sensitive to the examples selected.

The initial semantic analysis compared 496 pairs. The retrieval prototype indexed 32 chunks. The [notebooks](notebooks/) also cover preprocessing, exploratory analysis, feature extraction and recommendation experiments.

</details>

## Run locally

These commands use Windows PowerShell and Python 3.12. The classifier can be evaluated independently of MySQL. The first setup downloads pretrained weights.

### 1. Install dependencies

```powershell
git clone https://github.com/k-sruthi3/CampusMind-AI.git
Set-Location CampusMind-AI
py -3.12 -m venv venv
.\venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

If the English spaCy pipeline is missing, run `python -m spacy download en_core_web_sm`.

### 2. Build and check the classifier

On a fresh clone, download the sentence encoder and train the classifier once.

```powershell
python -c "from sentence_transformers import SentenceTransformer as ST; ST('sentence-transformers/all-MiniLM-L6-v2').save('models/sentence_transformer')"
python -m src.train_hybrid
```

The [training script](src/train_hybrid.py) reads [32 sample notices](data/sample/announcements.csv) and [32 additional notices](data/phase15/batch_A.csv). The eight labels are Placement, Internship, Examination, Hackathon, Scholarship, Workshop, Academic and General Notice.

If you already have a locally trained hybrid model, run the check below. It compares predictions against a temporary rebuild and leaves the installed model unchanged.

```powershell
python -m src.train_hybrid --check
```

The recorded run achieved 13/16 correct and 16/16 prediction agreement. Agreement measures reproducibility, including the three incorrect predictions.

### 3. Prepare Lumi and start Django

Download the tokenizer and generation model once for local Q&A.

```powershell
python -c "from transformers import AutoTokenizer, AutoModelForSeq2SeqLM; name='google/flan-t5-small'; dest='models/flan_t5_small'; AutoTokenizer.from_pretrained(name).save_pretrained(dest); AutoModelForSeq2SeqLM.from_pretrained(name, use_safetensors=True).save_pretrained(dest)"
```

Start MySQL, create a local database and configure the connection and required local settings using [config/settings.py](config/settings.py). Keep credentials out of version control. The original development database was named `campusmind_db`.

```powershell
python manage.py check
python manage.py migrate
python manage.py createsuperuser
python manage.py runserver
```

Open [the student dashboard](http://127.0.0.1:8000/) or [Django admin](http://127.0.0.1:8000/admin/). A new database starts empty. The [sample internship PDF](data/sample/CampusMind-Python-Internship.pdf) is fictional and intended for staff testing.

### 4. Run the tests

Use a local MySQL account that can create and remove the separate Django test database. Run the commands from the project root with the virtual environment active.

```powershell
python manage.py makemigrations --check --dry-run
python manage.py test --verbosity 1
```

## Repository guide

| Directory | Contents |
| --- | --- |
| [accounts/](accounts/) | Registration, authentication routes and student profiles |
| [announcements/](announcements/) | Staff tools, notice board, bookmarks, recommendations and reminders |
| [assistant_ai/](assistant_ai/) | Lumi chat interface and answer history |
| [src/](src/) | AI modules and hybrid training code |
| [templates/](templates/) and [static/wonderland/](static/wonderland/) | Shared layouts, forms, illustrations and dashboard interactions |
| [notebooks/](notebooks/) | Eleven experiments from data exploration to retrieval-augmented Q&A |

## Next steps

- Evaluate on a larger, independently labeled set of full notices grouped by event.
- Improve handling of course timetables, registrations and other ambiguous academic headlines.
- Add reviewed OCR support for scanned PDFs and evaluate multilingual notices.

## Author

**Koppineni Sruthi** · B.Tech in Information Technology · [GitHub](https://github.com/k-sruthi3)
