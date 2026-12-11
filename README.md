# CaseMatch

CaseMatch is a clinical case discovery and comparison platform. It helps users find historically documented cases with similar clinical features, understand why cases were retrieved, inspect important differences, and follow the original source references.

CaseMatch is a research and information-discovery tool. It is not intended to diagnose conditions, recommend treatment, or replace professional clinical judgement.

## Project status

Early development — dataset audit and retrieval benchmark validation.

## Initial development goals

- Establish a reproducible, licence-aware public dataset audit.
- Build a reliable patient-to-patient retrieval baseline.
- Evaluate retrieval quality against an official benchmark before adding advanced models.
- Explain matching and differing clinical features.
- Preserve source references and dataset provenance.
- Keep any future hospital records private and isolated by organisation.

## Initial benchmark

The initial research benchmark is the Patient-to-Patient Retrieval (PPR) task from PMC-Patients / PMC-Patients-ReCDS. Dataset files, versions, licences, and benchmark split definitions will be documented before use.

The benchmark is intended for research and engineering evaluation. Its relevance labels are based on the dataset authors' annotation methodology and should not be treated as clinical ground truth.

## Principles

- Free and open-source tools where practical.
- No paid APIs or services in the initial build.
- No real identifiable patient information in public development or demonstrations.
- No unvalidated clinical claims or misleading similarity percentages.
- Reproducible data handling, automated tests, and documented limitations.
- Never commit downloaded datasets, model weights, secrets, or local environment files unless a specific licence and repository policy explicitly allow it.

## Planned technology

The implementation choices will be finalised after the dataset audit and baseline requirements are verified. The project will prefer a small, maintainable Python-based backend and open-source retrieval components.

## Disclaimer

CaseMatch is a software research project for clinical case discovery. Search results are not diagnoses, treatment recommendations, or a substitute for review by qualified healthcare professionals.