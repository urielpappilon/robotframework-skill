*** Settings ***
Documentation    Synthetic suite for the compliance listener example (D5).
Library          Collections

*** Test Cases ***
Audit Event One
    Log    first audited test

Audit Event Two
    Log    second audited test

Audit Event Three
    Log    third audited test
