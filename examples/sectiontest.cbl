      * PROCEDURE DIVISION sections and PERFORM ranges (audit P05, C07,
      * C08, C18, C20). Expected output verified against GnuCOBOL 3.1.2.
       IDENTIFICATION DIVISION.
       PROGRAM-ID. SECTIONTEST.
       DATA DIVISION.
       WORKING-STORAGE SECTION.
       01 WS-I        PIC 99 VALUE 0.
       01 WS-N        PIC 9  VALUE 3.
       01 WS-TRACE    PIC X(40) VALUE SPACES.
       01 WS-POS      PIC 99 VALUE 1.
       PROCEDURE DIVISION.
       MAIN-SECTION SECTION.
       MAIN-START.
           DISPLAY "perform a section:".
           PERFORM WORK-SECTION.
           DISPLAY "perform thru with GO TO inside the range:".
           PERFORM P1 THRU P3.
           DISPLAY "perform para until:".
           MOVE 0 TO WS-I.
           PERFORM BUMP UNTIL WS-I > 2.
           DISPLAY "perform para varying:".
           PERFORM SHOW-I VARYING WS-I FROM 1 BY 2 UNTIL WS-I > 5.
           DISPLAY "perform para n times / var times:".
           PERFORM SAY-HI 2 TIMES.
           PERFORM SAY-HI WS-N TIMES.
           DISPLAY "perform inline var times:".
           PERFORM WS-N TIMES
               DISPLAY "inline"
           END-PERFORM.
           DISPLAY "perform thru until, with test after:".
           MOVE 0 TO WS-I.
           PERFORM BUMP THRU SHOW-I WITH TEST AFTER UNTIL WS-I > 1.
           DISPLAY "exit section:".
           PERFORM EXITING-SECTION.
           DISPLAY "exit paragraph:".
           PERFORM EXIT-PARA.
           EXIT PROGRAM.
           DISPLAY "after EXIT PROGRAM (a no-op in a main program)".
           GO TO LAST-SECTION.
       NEVER-RUN.
           DISPLAY "never".

       WORK-SECTION SECTION.
       W1.
           DISPLAY "  W1".
       W2.
           DISPLAY "  W2".
       W2-EXIT.
           EXIT.

       RANGE-SECTION SECTION.
       P1.
           DISPLAY "  P1".
           GO TO P3.
       P2.
           DISPLAY "  P2 (must not run)".
       P3.
           DISPLAY "  P3".

       LOOP-SECTION SECTION.
       BUMP.
           ADD 1 TO WS-I.
       SHOW-I.
           DISPLAY "  I=" WS-I.
       SAY-HI.
           DISPLAY "  hi".

       EXITING-SECTION SECTION.
       E1.
           DISPLAY "  E1".
           EXIT SECTION.
           DISPLAY "  E1 (must not run)".
       E2.
           DISPLAY "  E2 (must not run)".

       EXIT-SECTION SECTION.
       EXIT-PARA.
           DISPLAY "  X1".
           IF WS-N = 3
               EXIT PARAGRAPH
           END-IF.
           DISPLAY "  X1 (must not run)".

       LAST-SECTION SECTION.
       L1.
           DISPLAY "GO TO a section, then fall through it:".
       L2.
           DISPLAY "  L2".
       FALL-SECTION SECTION.
       F1.
           DISPLAY "  F1 (fell into the next section)".
           GOBACK.
       F2.
           DISPLAY "never".
