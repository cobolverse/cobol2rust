       IDENTIFICATION DIVISION.
       PROGRAM-ID. PROBE.
       DATA DIVISION.
       WORKING-STORAGE SECTION.
       01 G VALUE SPACES.
          05 G1 PIC X(3).
          05 G2 PIC X(2).
       01 L PIC X(5) VALUE ALL "-".
       01 Z PIC 9(3) VALUE ZERO.
       PROCEDURE DIVISION.
           DISPLAY "[" G "][" L "][" Z "]".
           STOP RUN.
