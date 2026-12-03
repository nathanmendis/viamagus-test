# Approach

## Problem Summary

The comanpy needs an internal project repoting system that can answer question about porject performance using give datasets, the main challenge is that data is distributed across multiple sources and some records might be incomplete

The goal of the system is to answer 6 predefined questions namely - project hours,budget, variance, milstones, open tickers, total spend ,etc.

Requriements are:
Accuracy
Traceability
## Technical Approach

#scope
- main focus on the 6 assesment quesitons  throguht a small natural language interface
-expose api endpoitns for health checks , project metrics and natural language quesitons 

#Approach 
- We will be using an hybrid deterministc analysis architecture 
- The given data pipeline will be used for EDA processing 

#Architecuture
1. Data layer: For loading CSV files and EDA
2. Analytics Layer : Python functions for calculating req metrics 
3. Ai Layer : LLM to interpret natural langugae questions and identify approprate analystical function 
4. Validation layer: Answer checks , if unspported question return UNANSWEABLE
5. API layer : implement following endpoitns 
/health ,/api/metrics,/api/ask


Im using this as i dont want the llm to be responsible for any evaluation or mathematical calculations
<!-- Outline your solution architecture, data pipeline, and implementation steps. -->
    
## AI Tool Usage

<!-- Document how you used Cadra (OpenCode) during development — prompts, iterations, and what worked. -->

## Trade-offs & Limitations

<!-- Note compromises, assumptions, and what you would improve with more time. -->
