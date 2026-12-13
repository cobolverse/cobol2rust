       IDENTIFICATION DIVISION.
       PROGRAM-ID. PROBE.
       DATA DIVISION.
       WORKING-STORAGE SECTION.
       01 A PIC 9(3)V9(4) VALUE 1.
       01 B PIC 9(2)V9 VALUE 3.
       01 R PIC 9(3)V9(6).
       PROCEDURE DIVISION.
           COMPUTE R = A / B * 3 + 0.5.
           DISPLAY R.
           COMPUTE R = (A + 0.0001) / 7.
           DISPLAY R.
           STOP RUN.
