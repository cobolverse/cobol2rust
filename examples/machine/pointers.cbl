      * machine backend: POINTER and PROGRAM-POINTER -- SET TO ENTRY,
      * TO NULL, TO another pointer, TO ADDRESS OF; = NULL and pointer
      * comparisons; CALL through a PROGRAM-POINTER (a callback table);
      * a pointer passed BY REFERENCE and stored by the callee.
       IDENTIFICATION DIVISION.
       PROGRAM-ID. MPTRS.
       DATA DIVISION.
       WORKING-STORAGE SECTION.
       01 CALLBACKS.
          05 CB-PTR             PROGRAM-POINTER OCCURS 3.
       01 CB-SAVED              PROGRAM-POINTER VALUE NULL.
       01 CB-OTHER              PROGRAM-POINTER.
       01 DATA-PTR              USAGE POINTER.
       01 DATA-PTR-2            USAGE POINTER.
       01 WORD                  PIC X(6) VALUE "start".
       01 OTHER-WORD            PIC X(6).
       01 N                     PIC 9(4) VALUE 5.
       01 I                     PIC 9.
       PROCEDURE DIVISION.
           IF CB-SAVED = NULL
               DISPLAY "saved is null"
           END-IF
           SET CB-PTR(1) TO ENTRY "TIMES-TWO"
           SET CB-PTR(2) TO ENTRY "SHOUT"
           SET CB-PTR(3) TO NULL
           PERFORM VARYING I FROM 1 BY 1 UNTIL I > 3
               IF CB-PTR(I) NOT = NULL
                   CALL CB-PTR(I) USING N WORD
                   DISPLAY I ": " N " " WORD
               ELSE
                   DISPLAY I ": no callback"
               END-IF
           END-PERFORM
           CALL "REGISTER" USING CB-SAVED CB-PTR(2)
           IF CB-SAVED NOT = NULL
               CALL CB-SAVED USING N WORD
               DISPLAY "saved: " N " " WORD
           END-IF
           SET CB-OTHER TO CB-PTR(1)
           IF CB-OTHER = CB-PTR(1)
               DISPLAY "same callback"
           END-IF
           IF CB-OTHER NOT = CB-PTR(2)
               DISPLAY "different callback"
           END-IF
           SET CB-OTHER TO ENTRY "NOT-LINKED"
           SET DATA-PTR TO ADDRESS OF WORD
           SET DATA-PTR-2 TO ADDRESS OF WORD
           IF DATA-PTR = DATA-PTR-2
               DISPLAY "same address"
           END-IF
           SET DATA-PTR-2 TO ADDRESS OF OTHER-WORD
           IF DATA-PTR NOT = DATA-PTR-2
               DISPLAY "different address"
           END-IF
           SET DATA-PTR TO NULL
           IF DATA-PTR = NULL
               DISPLAY "data pointer is null"
           END-IF
           STOP RUN.

       IDENTIFICATION DIVISION.
       PROGRAM-ID. TIMES-TWO.
       DATA DIVISION.
       LINKAGE SECTION.
       01 LK-N                  PIC 9(4).
       01 LK-WORD               PIC X(6).
       PROCEDURE DIVISION USING LK-N LK-WORD.
           COMPUTE LK-N = LK-N * 2
           GOBACK.
       END PROGRAM TIMES-TWO.

       IDENTIFICATION DIVISION.
       PROGRAM-ID. SHOUT.
       DATA DIVISION.
       LINKAGE SECTION.
       01 LK-N                  PIC 9(4).
       01 LK-WORD               PIC X(6).
       PROCEDURE DIVISION USING LK-N LK-WORD.
           MOVE FUNCTION UPPER-CASE(LK-WORD) TO LK-WORD
           ADD 1 TO LK-N
           GOBACK.
       END PROGRAM SHOUT.

       IDENTIFICATION DIVISION.
       PROGRAM-ID. REGISTER.
       DATA DIVISION.
       LINKAGE SECTION.
       01 LK-PTR                PROGRAM-POINTER.
       01 LK-FROM               PROGRAM-POINTER.
       PROCEDURE DIVISION USING LK-PTR LK-FROM.
           SET LK-PTR TO LK-FROM
           GOBACK.
       END PROGRAM REGISTER.

       END PROGRAM MPTRS.
