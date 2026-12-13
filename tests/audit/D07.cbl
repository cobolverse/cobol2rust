       IDENTIFICATION DIVISION.
       PROGRAM-ID. PROBE.
       DATA DIVISION.
       WORKING-STORAGE SECTION.
       01 R.
          05 N PIC S9(4) VALUE -42.
          05 X REDEFINES N PIC X(4).
       PROCEDURE DIVISION.
           DISPLAY "[" X "]".
           MOVE "0123" TO X.
           DISPLAY N.
           STOP RUN.
