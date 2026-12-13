       IDENTIFICATION DIVISION.
       PROGRAM-ID. PROBE.
       DATA DIVISION.
       WORKING-STORAGE SECTION.
       01 REC.
          05 PART-A.
             10 A1 PIC X(2) VALUE "AB".
             10 A2 PIC 9(2) VALUE 12.
          05 PART-B PIC X(3) VALUE "XYZ".
       01 REC2.
          05 PART-A.
             10 A1 PIC X(2).
             10 A2 PIC 9(2).
          05 PART-B PIC X(3).
       PROCEDURE DIVISION.
           MOVE REC TO REC2.
           DISPLAY REC2.
           STOP RUN.
