       IDENTIFICATION DIVISION.
       PROGRAM-ID. PROBE.
       DATA DIVISION.
       WORKING-STORAGE SECTION.
       01 A PIC 9 VALUE 1.
       01 B PIC X VALUE "Y".
       PROCEDURE DIVISION.
           EVALUATE A ALSO B
               WHEN 1 ALSO "N" DISPLAY "one-n"
               WHEN 1 ALSO ANY DISPLAY "one-any"
               WHEN OTHER DISPLAY "other"
           END-EVALUATE.
           EVALUATE A
               WHEN NOT 2 DISPLAY "not two"
           END-EVALUATE.
           STOP RUN.
