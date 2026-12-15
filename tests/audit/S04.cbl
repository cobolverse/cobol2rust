       IDENTIFICATION DIVISION.
       PROGRAM-ID. PROBE.
       DATA DIVISION.
       WORKING-STORAGE SECTION.
       01 W-NAME PIC XX VALUE "XY".
       01 N PIC 9(3) VALUE 0.
       PROCEDURE DIVISION.
           DISPLAY "AA"
      -        "BB".
           MOVE 7 TO W-
      -NAME.
           DISPLAY N W-NAME.
           STOP RUN.
