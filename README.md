# End-to-End E-Commerce Data Lake & Analytics Platform

## Project Overview

An end-to-end data engineering project that builds a scalable e-commerce data lake using AWS S3, Python, PySpark, SQL, and Apache Airflow.

The platform ingests e-commerce data, performs data cleaning and transformations, applies data quality checks, and creates analytics-ready datasets using a Medallion Architecture.

## Architecture

- **Data Storage:** Amazon S3
- **Data Ingestion:** Python, Boto3
- **Data Processing:** PySpark
- **Data Transformation:** SQL
- **Data Orchestration:** Apache Airflow
- **Data Catalog & Analytics:** AWS Glue Data Catalog, Amazon Athena
- **Version Control:** Git and GitHub
- **Testing & CI:** Pytest, GitHub Actions

## Data Lake Architecture

The project follows a Medallion Architecture:

- **Bronze:** Raw ingested e-commerce data.
- **Silver:** Cleaned, validated, and deduplicated data.
- **Gold:** Business-ready fact tables, dimension tables, and aggregations.
- **Quarantine:** Invalid or rejected records.

## Data Sources

The project will work with the following datasets:

- Customers
- Products
- Orders
- Order Items
- Payments

## Key Engineering Concepts

- Batch data ingestion
- Incremental data processing
- Data deduplication
- Data quality validation
- Idempotent pipeline design
- Slowly Changing Dimensions (SCD)
- Fact and dimension modeling
- Pipeline orchestration
- Error handling and logging

## Project Goals

Build a production-style data engineering pipeline that demonstrates practical knowledge of AWS, PySpark, SQL, Python, data modeling, and workflow orchestration.

## Project Status

Currently under development.