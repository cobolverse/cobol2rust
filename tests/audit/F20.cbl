       IDENTIFICATION DIVISION.
       PROGRAM-ID. PROBE.
       ENVIRONMENT DIVISION.
       INPUT-OUTPUT SECTION.
       FILE-CONTROL.
           SELECT F1 ASSIGN TO "probe.dat"
               ORGANIZATION IS LINE SEQUENTIAL.
       DATA DIVISION.
       FILE SECTION.
       FD F1.
       01 R1 PIC X(5).
       01 R2.
          05 R2-A PIC X(2).
          05 R2-B PIC X(3).
       PROCEDURE DIVISION.
           OPEN OUTPUT F1.
           MOVE "HELLO" TO R1.
           WRITE R1.
           CLOSE F1.
           OPEN INPUT F1.
           READ F1.
           DISPLAY R2-A "/" R2-B.
           CLOSE F1.
           STOP RUN.
