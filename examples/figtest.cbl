      * Figurative constants in MOVE and comparisons (audit M17, K08).
      * Expected output verified against GnuCOBOL 3.1.2.
       IDENTIFICATION DIVISION.
       PROGRAM-ID. FIGTEST.
       DATA DIVISION.
       WORKING-STORAGE SECTION.
       01 A PIC X(4) VALUE SPACES.
       01 B PIC X(4) VALUE "AB".
       01 N PIC 9(3) VALUE 0.
       PROCEDURE DIVISION.
           IF A = SPACES DISPLAY "1 a=spaces" END-IF.
           MOVE HIGH-VALUES TO A.
           IF A = HIGH-VALUES DISPLAY "2 a=high" END-IF.
           IF A > B DISPLAY "3 a>b" END-IF.
           MOVE LOW-VALUES TO A.
           IF A = LOW-VALUES DISPLAY "4 a=low" END-IF.
           IF A < B DISPLAY "5 a<b" END-IF.
           IF B NOT = SPACES DISPLAY "6 b not spaces" END-IF.
           IF N = ZERO DISPLAY "7 n=zero" END-IF.
           IF N = ZEROS DISPLAY "8 n=zeros" END-IF.
           IF B > LOW-VALUE DISPLAY "9 b>low" END-IF.
           MOVE ALL "*" TO A.
           DISPLAY "10 " A.
           MOVE QUOTES TO A.
           DISPLAY "11 " A.
           STOP RUN.
