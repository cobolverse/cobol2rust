       IDENTIFICATION DIVISION.
       PROGRAM-ID. PICA.
      * PIC A(5) acceptance: alphanumerics and spaces only (cobol2rust#30)
       DATA DIVISION.
       WORKING-STORAGE SECTION.
       01 A PIC A(5) VALUE SPACES.
       PROCEDURE DIVISION.
           MOVE "ABC" TO A.
           DISPLAY A.
           MOVE "ABCDEFG" TO A.
           DISPLAY A.
           MOVE "A1C" TO A.
           DISPLAY A.
           STOP RUN.
