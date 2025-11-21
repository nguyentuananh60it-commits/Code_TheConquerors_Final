        </div> <!-- End page-content -->
    </div> <!-- End content-wrapper -->
</div> <!-- End main-container -->

<style>
    .footer {
        background: white;
        padding: 20px 30px;
        margin-top: 40px;
        border-top: 1px solid #e9ecef;
        text-align: center;
        color: #6c757d;
    }
    
    .footer p {
        margin: 5px 0;
        font-size: 14px;
    }
    
    .footer a {
        color: #667eea;
        text-decoration: none;
    }
    
    .footer a:hover {
        text-decoration: underline;
    }
</style>

<footer class="footer">
    <p>&copy; <?php echo date('Y'); ?> The Conquerors - Smart Bank-GL Reconcile AI</p>
    <p>Phát triển bởi <a href="#">The Conquerors Team</a></p>
</footer>

<?php
// Include Chat Widget ở mọi trang sau khi đăng nhập
include __DIR__ . '/chat_widget.php';
?>

</body>
</html>

