# CampusMind AI

## Project Overview

CampusMind AI is an intelligent academic information and opportunity management system designed to help students organize, understand and access academic announcements using Artificial Intelligence, Machine Learning and Natural Language Processing.

## Problem Statement

Students receive numerous academic notices, placement announcements, internship opportunities and examination updates through different communication channels. Managing this information manually can lead to missed deadlines, duplicate information and confusion regarding eligibility criteria.

## Proposed Features

- Automatic academic announcement classification
- Semantic duplicate detection
- Deadline extraction and change detection
- Placement and internship eligibility analysis
- Contradiction detection
- Personalized opportunity recommendations
- PDF document processing
- Multilingual announcement processing
- RAG-based AI question answering
- Interactive student dashboard

## Technologies

- Python
- Machine Learning
- Natural Language Processing
- Pandas and NumPy
- Scikit-learn
- Matplotlib and Seaborn
- Sentence Transformers
- Hugging Face Transformers
- PyTorch
- LLM and RAG
- Django
- MySQL
- HTML, CSS, JavaScript and Bootstrap

## Project Status

Under Development — Phase 1: Environment Setup.

# CampusMind AI

## Project Overview

CampusMind AI is an intelligent academic information and opportunity management system that uses Artificial Intelligence, Machine Learning, Natural Language Processing and Retrieval-Augmented Generation to organize and analyze academic announcements.

## Implemented Modules

- Academic announcement classification using machine learning
- Data preprocessing and exploratory data analysis
- TF-IDF feature extraction
- Model evaluation and hyperparameter tuning
- Semantic duplicate detection using Sentence Transformers
- Deadline and eligibility information extraction
- Rule-based contradiction and information change detection
- Personalized content-based recommendation system
- FAISS-based semantic document retrieval
- RAG question answering using FLAN-T5-Small
- PDF text extraction pipeline

## Technology Stack

- Python
- Pandas, NumPy, Matplotlib, Seaborn
- Scikit-learn
- spaCy
- PyTorch
- Hugging Face Transformers
- Sentence Transformers
- FAISS
- PyMuPDF
- Jupyter Notebook

## Dataset

The initial development dataset contains 32 synthetic academic announcements across eight categories.

Classification performance and other AI modules require further evaluation using a larger, real-world dataset.

## Installation

Create and activate a Python virtual environment, then install the dependencies using:

`pip install -r requirements.txt`

Copy `data/sample/announcements.csv` to `data/raw/announcements.csv`.

Install the spaCy English model if necessary:

`python -m spacy download en_core_web_sm`

Execute the notebooks in numerical order to reproduce the experiments and regenerate the model artifacts.

An internet connection is required for the initial pretrained model downloads.

## Project Status

AI/ML prototype modules implemented. Full-stack web application development using Django and MySQL is planned as the next phase.

## Future Enhancements

- Real-world dataset expansion and model improvement
- Django and MySQL integration
- Student authentication and personalized dashboards
- OCR and multilingual support
- Deployment and comprehensive testing

## Author

Koppineni Sruthi