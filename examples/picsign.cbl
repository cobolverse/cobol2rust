       IDENTIFICATION DIVISION.
       PROGRAM-ID. PICSIGN.
      * Repeated sign PICs: -(5)9.99 / +(3)9 (cobol2rust#34)
       DATA DIVISION.
       WORKING-STORAGE SECTION.
       01 A PIC -(5)9.99.
       01 B PIC +(3)9.
       01 C PIC -99.99.
       PROCEDURE DIVISION.
           MOVE 12 TO A.
           DISPLAY A.
           MOVE -12 TO A.
           DISPLAY A.
           MOVE 123456.78 TO A.
           DISPLAY A.
           MOVE 12 TO B.
           DISPLAY B.
           MOVE -12 TO B.
           DISPLAY B.
           MOVE 1234 TO B.
           DISPLAY B.
           MOVE 12.34 TO C.
           DISPLAY C.
           MOVE -12.34 TO C.
           DISPLAY C.
           STOP RUN.
