      * Numeric items seen as alphanumeric (audit M02, K07) and group
      * VALUE with figurative constants (D19). Expected output verified
      * against GnuCOBOL 3.1.2.
       IDENTIFICATION DIVISION.
       PROGRAM-ID. ALNUMMOVE.
       DATA DIVISION.
       WORKING-STORAGE SECTION.
       01 N4          PIC 9(4) VALUE 42.
       01 S3          PIC S9(3) VALUE -7.
       01 X6          PIC X(6).
       01 X3          PIC X(3) VALUE "042".
       01 N3          PIC 9(3) VALUE 42.
       01 G-ZERO VALUE ZEROS.
          05 GZ-A     PIC X(3).
          05 GZ-B     PIC 9(2).
       01 G-DASH VALUE ALL "-".
          05 GD-A     PIC X(4).
          05 GD-B     PIC X(2).
       01 L-STAR      PIC X(5) VALUE ALL "*".
       PROCEDURE DIVISION.
           MOVE N4 TO X6.
           DISPLAY "[" X6 "]".
           MOVE S3 TO X6.
           DISPLAY "[" X6 "]".
           MOVE 42 TO X6.
           DISPLAY "[" X6 "]".
           IF N3 = X3 DISPLAY "N3 = X3" ELSE DISPLAY "N3 <> X3".
           IF X3 = N4 DISPLAY "X3 = N4" ELSE DISPLAY "X3 <> N4".
           IF X3 > N4 DISPLAY "X3 > N4" ELSE DISPLAY "X3 <= N4".
           DISPLAY "[" G-ZERO "]".
           DISPLAY "[" G-DASH "]".
           DISPLAY "[" L-STAR "]".
           MOVE -123 TO X6.
           DISPLAY "[" X6 "]".
           MOVE +42 TO X6.
           DISPLAY "[" X6 "]".
           STOP RUN.
