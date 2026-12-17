# CampusMind AI

An AI-powered academic information and opportunity management system using Machine Learning, Natural Language Processing, Semantic Search, Recommendation Systems and Retrieval-Augmented Generation (RAG).

## Project Overview

CampusMind AI helps students organize, understand and access academic announcements, placement opportunities, internships, examinations, scholarships and institutional notices through intelligent information processing.

## Problem Statement

Students receive numerous announcements through different communication channels. Managing this information manually can result in missed deadlines, duplicate information, conflicting notices and confusion regarding eligibility requirements.

CampusMind AI aims to address these challenges through automated classification, information extraction, semantic analysis and personalized recommendations.

## Implemented Features

- Automatic academic announcement classification
- Data preprocessing and exploratory data analysis
- TF-IDF feature extraction
- Machine learning model comparison and hyperparameter tuning
- Semantic duplicate detection using Sentence Transformers
- Deadline and eligibility information extraction using spaCy and Regex
- Rule-based contradiction and deadline change detection
- Hybrid personalized opportunity recommendation system
- FAISS-based semantic document retrieval
- RAG-based question answering using FLAN-T5-Small
- PDF text extraction pipeline

## Technology Stack

| Category | Technologies |
|---|---|
| Programming | Python |
| Data Processing | Pandas, NumPy |
| Visualization | Matplotlib, Seaborn |
| Machine Learning | Scikit-learn |
| Natural Language Processing | spaCy, Regex, TF-IDF |
| Deep Learning | PyTorch |
| Semantic Search | Sentence Transformers, MiniLM, Cosine Similarity |
| Generative AI | Hugging Face Transformers, FLAN-T5-Small, RAG |
| Vector Search | FAISS |
| Document Processing | PyMuPDF |
| Development Tools | VS Code, Jupyter Notebook, Git, GitHub |

## Machine Learning Algorithms

- Multinomial Naive Bayes
- Logistic Regression
- Support Vector Machine
- Random Forest
- K-Nearest Neighbors

## Dataset

The initial development dataset consists of 32 synthetic academic announcements distributed across eight categories:

- Placement
- Internship
- Examination
- Hackathon
- Scholarship
- Workshop
- Academic
- General Notice

The sample dataset is available in `data/sample/announcements.csv`.

## Prototype Results

| Metric | Result |
|---|---|
| Total announcements | 32 |
| Announcement categories | 8 |
| ML algorithms compared | 5 |
| Hyperparameter configurations tested | 18 |
| Baseline classification accuracy | 50% |
| Optimized classification accuracy | 25% |
| Best cross-validation macro F1-score during tuning | 0.7292 |
| Sentence embedding dimensions | 384 |
| Announcement pairs analyzed | 496 |
| Recommendation filtering test | 2 expected matches out of 5 examples |
| RAG knowledge base chunks | 32 |
| Vector retrieval engine | FAISS |
| Generative model | FLAN-T5-Small |

These results represent initial prototype experiments using a small synthetic dataset. Further real-world data collection and comprehensive evaluation are required to establish reliable performance.

## Project Structure

- `data/sample/` — Synthetic sample dataset
- `notebooks/` — AI/ML development and experiments
- `reports/` — Visualizations and model evaluation graphs
- `src/` — Python source modules
- `requirements.txt` — Project dependencies
- `.gitignore` — Git exclusion rules

## Installation and Execution

1. Clone the GitHub repository.
2. Create and activate a Python virtual environment.
3. Install dependencies using `pip install -r requirements.txt`.
4. Install the spaCy English model using `python -m spacy download en_core_web_sm` if necessary.
5. Create `data/raw/` and copy the sample announcement dataset into it.
6. Execute the Jupyter notebooks in numerical order.
7. Regenerate the trained models, sentence embeddings and FAISS index locally.

An internet connection is required for initial pretrained model downloads.

## Project Status

**Under active development — Initial AI/ML and Generative AI prototype implemented.**

Full-stack application development using Django and MySQL is the next planned phase.

## Future Enhancements

- Real-world academic dataset collection
- Improved classification performance
- Django backend and MySQL database integration
- Student registration and authentication
- Interactive student dashboard
- Automated notifications and deadline reminders
- OCR-based scanned document processing
- Multilingual announcement processing
- Comprehensive testing and deployment

## Author

**Koppineni Sruthi**

B.Tech — Information Technology