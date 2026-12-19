       IDENTIFICATION DIVISION.
       PROGRAM-ID. RND.
      * cobol2rust#5: ROUNDED follows the receiver, as the standard,
      * GnuCOBOL and gcobol have it.
       DATA DIVISION.
       WORKING-STORAGE SECTION.
       01 A        PIC 9(3)V99 VALUE 2.00.
       01 D        PIC 9(3)V99 VALUE 0.
       01 Q        PIC 9(3) VALUE 0.
       PROCEDURE DIVISION.
       MAIN-PARA.
           COMPUTE D ROUNDED = A / 3
           DISPLAY "D " D
           COMPUTE Q ROUNDED = 7 / 2
           DISPLAY "Q " Q
           STOP RUN.
