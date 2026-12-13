       IDENTIFICATION DIVISION.
       PROGRAM-ID. PROBE.
       DATA DIVISION.
       WORKING-STORAGE SECTION.
       01 N PIC 9 VALUE 2.
       01 T.
          05 E PIC X OCCURS 1 TO 5 DEPENDING ON N.
       PROCEDURE DIVISION.
           MOVE "A" TO E(1).
           MOVE "B" TO E(2).
           DISPLAY E(1) E(2).
           STOP RUN.
