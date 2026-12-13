       IDENTIFICATION DIVISION.
       PROGRAM-ID. PROBE.
       ENVIRONMENT DIVISION.
       INPUT-OUTPUT SECTION.
       FILE-CONTROL.
           SELECT F1 ASSIGN TO "probe.dat"
               ORGANIZATION IS SEQUENTIAL.
       DATA DIVISION.
       FILE SECTION.
       FD F1.
       01 R1 PIC X(5).
       WORKING-STORAGE SECTION.
       01 W PIC X(5) VALUE "WORLD".
       PROCEDURE DIVISION.
           OPEN OUTPUT F1.
           MOVE "HELLO" TO R1.
           WRITE R1.
           CLOSE F1.
           OPEN I-O F1.
           READ F1.
           REWRITE R1 FROM W.
           CLOSE F1.
           OPEN INPUT F1.
           READ F1.
           DISPLAY R1.
           CLOSE F1.
           STOP RUN.
