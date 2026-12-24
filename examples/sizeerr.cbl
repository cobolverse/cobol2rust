       IDENTIFICATION DIVISION.
       PROGRAM-ID. SIZEERR.
      * [NOT] ON SIZE ERROR on arithmetic (cobol2rust#42): GnuCOBOL fires
      * the handler when the integer part of the result does not fit the
      * receiver (|v| >= 10^indig, ROUNDED first, sign irrelevant).
       DATA DIVISION.
       WORKING-STORAGE SECTION.
       01 A PIC 9(2) VALUE 95.
       01 X PIC 9(2) VALUE 5.
       01 N PIC S9(3) VALUE -50.
       01 U PIC 9(2) VALUE 0.
       01 D PIC 9(2)V99 VALUE 0.
       01 M PIC 9(4) VALUE 100.
       01 Q PIC 9(3) VALUE 0.
       01 Z PIC 9(1)V9 VALUE 0.
       PROCEDURE DIVISION.
           ADD 10 TO A ON SIZE ERROR
               DISPLAY "ovf-add"
           END-ADD
           DISPLAY "A=" A
           ADD 10 TO X ON SIZE ERROR
               DISPLAY "ovf-addx"
           NOT ON SIZE ERROR
               DISPLAY "ok-addx"
           END-ADD
           DISPLAY "X=" X
           COMPUTE U = N ON SIZE ERROR
               DISPLAY "ovf-neg"
           NOT ON SIZE ERROR
               DISPLAY "ok-neg"
           END-COMPUTE
           DISPLAY "U=" U
           COMPUTE D = 1234.56 ON SIZE ERROR
               DISPLAY "ovf-dec"
           END-COMPUTE
           DISPLAY "D=" D
           MULTIPLY M BY M ON SIZE ERROR
               DISPLAY "ovf-mul"
           NOT ON SIZE ERROR
               DISPLAY "ok-mul"
           END-MULTIPLY
           DISPLAY "M=" M
           DIVIDE 999 BY 1 GIVING Q ON SIZE ERROR
               DISPLAY "ovf-div"
           END-DIVIDE
           DISPLAY "Q=" Q
           DIVIDE 5000 BY 1 GIVING Q ON SIZE ERROR
               DISPLAY "ovf-div2"
           END-DIVIDE
           DISPLAY "Q=" Q
           COMPUTE Z ROUNDED = 9.95 ON SIZE ERROR
               DISPLAY "ovf-rnd"
           END-COMPUTE
           DISPLAY "Z=" Z
           STOP RUN.
