       IDENTIFICATION DIVISION.
       PROGRAM-ID. PROBE.
       DATA DIVISION.
       WORKING-STORAGE SECTION.
       01 A PIC 9 VALUE 1.
       PROCEDURE DIVISION.
      D    DISPLAY "debug line (off without WITH DEBUGGING MODE)".
      /    page eject comment
           DISPLAY "after".
           STOP RUN.
