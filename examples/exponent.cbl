      * Exponentiation ** (audit A12): binds tighter than * / and is
      * right-associative.  Computed in f64 with truncation for integer
      * results -- exact for the magnitudes real programs use.
       IDENTIFICATION DIVISION.
       PROGRAM-ID. EXPONENT.
       DATA DIVISION.
       WORKING-STORAGE SECTION.
       01 A PIC 9(4) VALUE 0.
       01 B PIC 9 VALUE 3.
       PROCEDURE DIVISION.
           COMPUTE A = 2 ** B + 10 ** 2.
           DISPLAY A.
           COMPUTE A = 2 ** 3 ** 2.
           DISPLAY A.
           COMPUTE A = 3 ** 0.
           DISPLAY A.
           STOP RUN.
