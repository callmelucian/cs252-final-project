# Group 05 Topic Selection Report: Fair meeting-point planning for student groups

## Motivation

- Existing map navigation tools (Google Maps + Gemini) only excel in finding location from a single point.
- Social media has scattered place reviews that are hard to conveniently perform spatial searches.
- For group meetings, we usually have to estimate the midpoint and find nearby locations. Problems arise when we have a group of multiple people, different personal preferences (price limits, styles, etc.), to our knowledge, none of the existing tools/applications have supported such kinds of features.

## Problem definition

- The "what?" problem: We design an application that searches for best candidates given the locations of the group and other informations such as departing time, preferences, budgets, etc. The application is intially designed for limited areas in HCMC but is meant to be scalable in the future.
- Input: The application receives requests from the user in the form of text queries/field .
- Output: A list of candidate locations.

## Initial 4 pillars of Computational Thinking

- Decomposition: A good application requires multiple aspects
  - Good datasets:
    - Accurate street-map data with quality traffic state approximation.
    - Diverse list of places of interests with pricing, multi-dimension descriptor, etc.
    - Weather informations.
  - Algorithmic routing & efficiency: Route searching must be as fast as Google Map to be competitive.
  - Multi-objective search engine: The application should be able to support searching by multiple aspects
    - Spatial distance.
    - Pricing.
    - Personal preferences.
- Pattern recognition:
  1. Due to the nature of planar graphs, the candidates usually appear around the geometrical centroid of all input locations.
- Abstraction:
- Algorithmic Design:
  - Stage 1: Spatial bounding & candidate shortlist.
  - Stage 2: Scoring candidates using designed metrics and database.
  - Stage 3: Multiple objective ranking.

## Solutions we are planning to do

## Feasiblity