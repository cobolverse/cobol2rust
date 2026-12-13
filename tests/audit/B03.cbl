       IDENTIFICATION DIVISION.
       PROGRAM-ID. PROBE.
       DATA DIVISION.
       WORKING-STORAGE SECTION.
       01 T.
          05 E PIC 9 OCCURS 4.
       PROCEDURE DIVISION.
           MOVE 3 TO E(1). MOVE 1 TO E(2).
           MOVE 4 TO E(3). MOVE 2 TO E(4).
           SORT E ASCENDING.
           DISPLAY E(1) E(2) E(3) E(4).
           STOP RUN.
