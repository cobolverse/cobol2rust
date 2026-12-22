       IDENTIFICATION DIVISION.
       PROGRAM-ID. DOTLIT.
      * Numeric literals that start with a decimal point (cobol2rust#31)
       DATA DIVISION.
       WORKING-STORAGE SECTION.
       01 D PIC V999 VALUE .085.
       01 E PIC 99V99.
       PROCEDURE DIVISION.
           DISPLAY D.
           MOVE .085 TO E.
           DISPLAY E.
           COMPUTE D = D + .085.
           DISPLAY D.
           STOP RUN.
