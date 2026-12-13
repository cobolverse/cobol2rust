       IDENTIFICATION DIVISION.
       PROGRAM-ID. PROBE.
       ENVIRONMENT DIVISION.
       INPUT-OUTPUT SECTION.
       FILE-CONTROL.
           SELECT OUT-F ASSIGN TO "probe.dat"
               ORGANIZATION IS LINE SEQUENTIAL.
       DATA DIVISION.
       FILE SECTION.
       FD OUT-F.
       01 OUT-REC PIC X(5).
       PROCEDURE DIVISION.
           OPEN OUTPUT OUT-F.
           MOVE "HELLO" TO OUT-REC.
           WRITE OUT-REC.
           CLOSE OUT-F.
           OPEN INPUT OUT-F.
           READ OUT-F AT END DISPLAY "eof".
           DISPLAY OUT-REC.
           CLOSE OUT-F.
           STOP RUN.
