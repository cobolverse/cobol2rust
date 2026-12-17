      * Abbreviated relation conditions (audit K03): after AND/OR the
      * previous relation repeats with the same left operand.
       IDENTIFICATION DIVISION.
       PROGRAM-ID. ABBREVCOND.
       DATA DIVISION.
       WORKING-STORAGE SECTION.
       01 A PIC 9 VALUE 3.
       01 B PIC 9 VALUE 9.
       PROCEDURE DIVISION.
           IF A = 1 OR 3 DISPLAY "one or three".
           IF A > 1 AND < 5 DISPLAY "between".
           IF A = 2 OR 3 OR 9 DISPLAY "two-three-nine".
           IF A = B OR 3 DISPLAY "eq-b".
           STOP RUN.
