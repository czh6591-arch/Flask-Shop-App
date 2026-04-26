from flask import Flask, render_template, request, redirect, url_for, session, flash, jsonify
from flask_sqlalchemy import SQLAlchemy
from werkzeug.security import generate_password_hash, check_password_hash
from datetime import datetime, timedelta
import uuid
import os

app = Flask(__name__)
app.config['SECRET_KEY'] = 'your-secret-key-here-change-in-production'
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///shop.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

db = SQLAlchemy(app)


class User(db.Model):
    id = db.Column(db.String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    email = db.Column(db.String(120), unique=True, nullable=False)
    password_hash = db.Column(db.String(256), nullable=False)
    is_guest = db.Column(db.Boolean, default=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    addresses = db.relationship('Address', backref='user', lazy=True)
    cart_items = db.relationship('CartItem', backref='user', lazy=True)
    favorites = db.relationship('Favorite', backref='user', lazy=True)
    orders = db.relationship('Order', backref='user', lazy=True)

    def set_password(self, password):
        self.password_hash = generate_password_hash(password)

    def check_password(self, password):
        return check_password_hash(self.password_hash, password)


class Category(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(50), unique=True, nullable=False)
    
    products = db.relationship('Product', backref='category', lazy=True)


class Product(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    description = db.Column(db.Text, nullable=False)
    price = db.Column(db.Float, nullable=False)
    image_url = db.Column(db.String(255), nullable=False)
    category_id = db.Column(db.Integer, db.ForeignKey('category.id'), nullable=False)
    has_sizes = db.Column(db.Boolean, default=False)
    sizes = db.Column(db.String(255))
    
    cart_items = db.relationship('CartItem', backref='product', lazy=True)
    favorites = db.relationship('Favorite', backref='product', lazy=True)
    order_items = db.relationship('OrderItem', backref='product', lazy=True)


class CartItem(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.String(36), db.ForeignKey('user.id'), nullable=False)
    product_id = db.Column(db.Integer, db.ForeignKey('product.id'), nullable=False)
    quantity = db.Column(db.Integer, default=1)
    size = db.Column(db.String(20))
    
    @property
    def total_price(self):
        user = User.query.get(self.user_id)
        price = self.product.price
        if user and not user.is_guest:
            price = price * 0.95
        return price * self.quantity


class Favorite(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.String(36), db.ForeignKey('user.id'), nullable=False)
    product_id = db.Column(db.Integer, db.ForeignKey('product.id'), nullable=False)


class Address(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.String(36), db.ForeignKey('user.id'), nullable=False)
    name = db.Column(db.String(100), nullable=False)
    phone = db.Column(db.String(20), nullable=False)
    address = db.Column(db.String(500), nullable=False)
    is_default = db.Column(db.Boolean, default=False)


class Order(db.Model):
    id = db.Column(db.String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    user_id = db.Column(db.String(36), db.ForeignKey('user.id'), nullable=False)
    address_id = db.Column(db.Integer, db.ForeignKey('address.id'), nullable=False)
    total_amount = db.Column(db.Float, nullable=False)
    status = db.Column(db.String(50), default='订单未支付')
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    expires_at = db.Column(db.DateTime, default=lambda: datetime.utcnow() + timedelta(minutes=15))
    
    items = db.relationship('OrderItem', backref='order', lazy=True)
    address = db.relationship('Address', backref='orders', lazy=True)

    @property
    def time_remaining(self):
        if self.status != '订单未支付':
            return 0
        remaining = self.expires_at - datetime.utcnow()
        return max(0, int(remaining.total_seconds()))


class OrderItem(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    order_id = db.Column(db.String(36), db.ForeignKey('order.id'), nullable=False)
    product_id = db.Column(db.Integer, db.ForeignKey('product.id'), nullable=False)
    quantity = db.Column(db.Integer, nullable=False)
    size = db.Column(db.String(20))
    price = db.Column(db.Float, nullable=False)


def get_or_create_guest_user():
    guest_id = session.get('guest_id')
    if not guest_id:
        guest_id = str(uuid.uuid4())
        session['guest_id'] = guest_id
        guest_user = User(
            id=guest_id,
            email=f'guest_{guest_id}@example.com',
            is_guest=True
        )
        guest_user.set_password(str(uuid.uuid4()))
        db.session.add(guest_user)
        db.session.commit()
    return guest_id


def get_current_user():
    user_id = session.get('user_id')
    if user_id:
        return User.query.get(user_id)
    
    guest_id = session.get('guest_id')
    if guest_id:
        guest_user = User.query.get(guest_id)
        if guest_user:
            return guest_user
    
    guest_id = str(uuid.uuid4())
    session['guest_id'] = guest_id
    guest_user = User(
        id=guest_id,
        email=f'guest_{guest_id}@example.com',
        is_guest=True
    )
    guest_user.set_password(str(uuid.uuid4()))
    db.session.add(guest_user)
    db.session.commit()
    return guest_user


@app.route('/')
def index():
    categories = Category.query.all()
    products_by_category = {}
    for category in categories:
        products_by_category[category] = Product.query.filter_by(category_id=category.id).all()
    
    current_user = get_current_user()
    return render_template('index.html', 
                         products_by_category=products_by_category,
                         current_user=current_user)


@app.route('/product/<int:product_id>')
def product_detail(product_id):
    product = Product.query.get_or_404(product_id)
    current_user = get_current_user()
    is_favorite = False
    
    if current_user:
        favorite = Favorite.query.filter_by(user_id=current_user.id, product_id=product_id).first()
        is_favorite = favorite is not None
    
    sizes = []
    if product.has_sizes and product.sizes:
        sizes = product.sizes.split(',')
    
    return render_template('product_detail.html', 
                         product=product, 
                         current_user=current_user,
                         is_favorite=is_favorite,
                         sizes=sizes)


@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        email = request.form.get('email')
        password = request.form.get('password')
        confirm_password = request.form.get('confirm_password')
        
        if not email or not password:
            flash('请填写所有必填项')
            return redirect(url_for('register'))
        
        if len(password) < 8:
            flash('密码长度至少为8位')
            return redirect(url_for('register'))
        
        if password != confirm_password:
            flash('两次密码不一致')
            return redirect(url_for('register'))
        
        existing_user = User.query.filter_by(email=email).first()
        if existing_user:
            flash('该邮箱已被注册')
            return redirect(url_for('register'))
        
        guest_id = session.get('guest_id')
        if guest_id:
            guest_user = User.query.get(guest_id)
            if guest_user:
                guest_user.email = email
                guest_user.is_guest = False
                guest_user.set_password(password)
                db.session.commit()
                session['user_id'] = guest_user.id
                session.pop('guest_id', None)
                flash('注册成功！您现在是会员了，购物可享受95折优惠！')
                return redirect(url_for('index'))
        else:
            user = User(email=email, is_guest=False)
            user.set_password(password)
            db.session.add(user)
            db.session.commit()
            session['user_id'] = user.id
            flash('注册成功！您现在是会员了，购物可享受95折优惠！')
            return redirect(url_for('index'))
    
    return render_template('register.html')


@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        email = request.form.get('email')
        password = request.form.get('password')
        
        user = User.query.filter_by(email=email, is_guest=False).first()
        
        if user and user.check_password(password):
            guest_id = session.get('guest_id')
            if guest_id:
                guest_user = User.query.get(guest_id)
                if guest_user:
                    for cart_item in guest_user.cart_items:
                        existing = CartItem.query.filter_by(
                            user_id=user.id,
                            product_id=cart_item.product_id,
                            size=cart_item.size
                        ).first()
                        if existing:
                            existing.quantity += cart_item.quantity
                        else:
                            cart_item.user_id = user.id
                    
                    for favorite in guest_user.favorites:
                        existing = Favorite.query.filter_by(
                            user_id=user.id,
                            product_id=favorite.product_id
                        ).first()
                        if not existing:
                            favorite.user_id = user.id
                    
                    db.session.commit()
                    db.session.delete(guest_user)
                    db.session.commit()
                
                session.pop('guest_id', None)
            
            session['user_id'] = user.id
            flash('登录成功！您现在是会员了，购物可享受95折优惠！')
            return redirect(url_for('index'))
        else:
            flash('邮箱或密码错误')
    
    return render_template('login.html')


@app.route('/logout')
def logout():
    session.pop('user_id', None)
    flash('已退出登录')
    return redirect(url_for('index'))


@app.route('/toggle_favorite/<int:product_id>')
def toggle_favorite(product_id):
    current_user = get_current_user()
    if not current_user:
        guest_id = get_or_create_guest_user()
        current_user = User.query.get(guest_id)
    
    favorite = Favorite.query.filter_by(user_id=current_user.id, product_id=product_id).first()
    
    if favorite:
        db.session.delete(favorite)
        flash('已取消收藏')
    else:
        favorite = Favorite(user_id=current_user.id, product_id=product_id)
        db.session.add(favorite)
        flash('已添加到收藏')
    
    db.session.commit()
    return redirect(url_for('product_detail', product_id=product_id))


@app.route('/favorites')
def favorites():
    current_user = get_current_user()
    if not current_user:
        return redirect(url_for('index'))
    
    favorite_products = []
    for favorite in current_user.favorites:
        favorite_products.append(favorite.product)
    
    return render_template('favorites.html', favorites=favorite_products, current_user=current_user)


@app.route('/add_to_cart/<int:product_id>', methods=['POST'])
def add_to_cart(product_id):
    current_user = get_current_user()
    if not current_user:
        guest_id = get_or_create_guest_user()
        current_user = User.query.get(guest_id)
    
    product = Product.query.get_or_404(product_id)
    size = request.form.get('size') if product.has_sizes else None
    
    if product.has_sizes and not size:
        flash('请选择尺码')
        return redirect(url_for('product_detail', product_id=product_id))
    
    existing_item = CartItem.query.filter_by(
        user_id=current_user.id,
        product_id=product_id,
        size=size
    ).first()
    
    if existing_item:
        existing_item.quantity += 1
    else:
        cart_item = CartItem(
            user_id=current_user.id,
            product_id=product_id,
            quantity=1,
            size=size
        )
        db.session.add(cart_item)
    
    db.session.commit()
    flash('商品已添加到购物车')
    return redirect(url_for('product_detail', product_id=product_id))


@app.route('/cart')
def cart():
    current_user = get_current_user()
    if not current_user:
        return redirect(url_for('index'))
    
    total_amount = 0
    for item in current_user.cart_items:
        total_amount += item.total_price
    
    return render_template('cart.html', 
                         cart_items=current_user.cart_items,
                         current_user=current_user,
                         total_amount=total_amount)


@app.route('/update_cart/<int:item_id>', methods=['POST'])
def update_cart(item_id):
    current_user = get_current_user()
    if not current_user:
        return redirect(url_for('index'))
    
    cart_item = CartItem.query.filter_by(id=item_id, user_id=current_user.id).first()
    if not cart_item:
        return redirect(url_for('cart'))
    
    action = request.form.get('action')
    if action == 'increase':
        cart_item.quantity += 1
    elif action == 'decrease':
        cart_item.quantity -= 1
        if cart_item.quantity <= 0:
            db.session.delete(cart_item)
    
    db.session.commit()
    return redirect(url_for('cart'))


@app.route('/remove_from_cart/<int:item_id>')
def remove_from_cart(item_id):
    current_user = get_current_user()
    if not current_user:
        return redirect(url_for('index'))
    
    cart_item = CartItem.query.filter_by(id=item_id, user_id=current_user.id).first()
    if cart_item:
        db.session.delete(cart_item)
        db.session.commit()
        flash('商品已从购物车移除')
    
    return redirect(url_for('cart'))


@app.route('/checkout', methods=['GET', 'POST'])
def checkout():
    current_user = get_current_user()
    if not current_user:
        return redirect(url_for('index'))
    
    if not current_user.cart_items:
        flash('购物车为空')
        return redirect(url_for('cart'))
    
    if request.method == 'POST':
        address_id = request.form.get('address_id')
        if not address_id:
            flash('请选择或创建收货地址')
            return redirect(url_for('checkout'))
        
        session['selected_address_id'] = address_id
        return redirect(url_for('payment'))
    
    default_address = None
    for addr in current_user.addresses:
        if addr.is_default:
            default_address = addr
            break
    
    if not current_user.addresses:
        return redirect(url_for('add_address', next='checkout'))
    
    total_amount = 0
    original_total = 0
    for item in current_user.cart_items:
        total_amount += item.total_price
        original_total += item.product.price * item.quantity
    
    discount = original_total - total_amount
    
    return render_template('checkout.html', 
                         current_user=current_user,
                         default_address=default_address,
                         total_amount=total_amount,
                         original_total=original_total,
                         discount=discount)


@app.route('/add_address', methods=['GET', 'POST'])
def add_address():
    current_user = get_current_user()
    if not current_user:
        return redirect(url_for('index'))
    
    next_page = request.args.get('next', 'checkout')
    
    if request.method == 'POST':
        name = request.form.get('name')
        phone = request.form.get('phone')
        address_text = request.form.get('address')
        is_default = request.form.get('is_default') == 'on'
        
        if not name or not phone or not address_text:
            flash('请填写所有必填项')
            return redirect(url_for('add_address'))
        
        if is_default:
            for addr in current_user.addresses:
                addr.is_default = False
        
        new_address = Address(
            user_id=current_user.id,
            name=name,
            phone=phone,
            address=address_text,
            is_default=is_default or not current_user.addresses
        )
        db.session.add(new_address)
        db.session.commit()
        
        flash('地址添加成功')
        
        if next_page == 'checkout':
            return redirect(url_for('checkout'))
        return redirect(url_for('addresses'))
    
    return render_template('add_address.html', current_user=current_user)


@app.route('/addresses')
def addresses():
    current_user = get_current_user()
    if not current_user:
        return redirect(url_for('index'))
    
    return render_template('addresses.html', 
                         current_user=current_user,
                         addresses=current_user.addresses)


@app.route('/edit_address/<int:address_id>', methods=['GET', 'POST'])
def edit_address(address_id):
    current_user = get_current_user()
    if not current_user:
        return redirect(url_for('index'))
    
    address = Address.query.filter_by(id=address_id, user_id=current_user.id).first()
    if not address:
        return redirect(url_for('addresses'))
    
    if request.method == 'POST':
        address.name = request.form.get('name')
        address.phone = request.form.get('phone')
        address.address = request.form.get('address')
        
        is_default = request.form.get('is_default') == 'on'
        if is_default:
            for addr in current_user.addresses:
                addr.is_default = False
        address.is_default = is_default
        
        db.session.commit()
        flash('地址已更新')
        return redirect(url_for('addresses'))
    
    return render_template('edit_address.html', address=address, current_user=current_user)


@app.route('/delete_address/<int:address_id>')
def delete_address(address_id):
    current_user = get_current_user()
    if not current_user:
        return redirect(url_for('index'))
    
    address = Address.query.filter_by(id=address_id, user_id=current_user.id).first()
    if address:
        db.session.delete(address)
        db.session.commit()
        flash('地址已删除')
    
    return redirect(url_for('addresses'))


@app.route('/payment', methods=['GET', 'POST'])
def payment():
    current_user = get_current_user()
    if not current_user:
        return redirect(url_for('index'))
    
    address_id = session.get('selected_address_id')
    if not address_id:
        return redirect(url_for('checkout'))
    
    address = Address.query.get(address_id)
    if not address or address.user_id != current_user.id:
        return redirect(url_for('checkout'))
    
    total_amount = 0
    for item in current_user.cart_items:
        total_amount += item.total_price
    
    if request.method == 'POST':
        payment_success = request.form.get('payment_success') == 'true'
        
        order = Order(
            user_id=current_user.id,
            address_id=address_id,
            total_amount=total_amount
        )
        
        db.session.add(order)
        db.session.flush()
        
        if payment_success:
            order.status = '订单已支付'
            for item in current_user.cart_items:
                order_item = OrderItem(
                    order_id=order.id,
                    product_id=item.product_id,
                    quantity=item.quantity,
                    size=item.size,
                    price=item.product.price * 0.95 if not current_user.is_guest else item.product.price
                )
                db.session.add(order_item)
                db.session.delete(item)
            flash('支付成功！订单已创建')
        else:
            order.status = '订单未支付'
            for item in current_user.cart_items:
                order_item = OrderItem(
                    order_id=order.id,
                    product_id=item.product_id,
                    quantity=item.quantity,
                    size=item.size,
                    price=item.product.price * 0.95 if not current_user.is_guest else item.product.price
                )
                db.session.add(order_item)
            flash('支付未成功，订单已保存，请在15分钟内完成支付')
        
        db.session.commit()
        session.pop('selected_address_id', None)
        
        return redirect(url_for('orders'))
    
    return render_template('payment.html', 
                         current_user=current_user,
                         address=address,
                         total_amount=total_amount)


@app.route('/orders')
def orders():
    current_user = get_current_user()
    if not current_user:
        return redirect(url_for('index'))
    
    for order in current_user.orders:
        if order.status == '订单未支付' and order.time_remaining <= 0:
            order.status = '订单已取消'
    
    db.session.commit()
    
    orders = Order.query.filter_by(user_id=current_user.id).order_by(Order.created_at.desc()).all()
    
    return render_template('orders.html', 
                         current_user=current_user,
                         orders=orders)


@app.route('/order/<order_id>')
def order_detail(order_id):
    current_user = get_current_user()
    if not current_user:
        return redirect(url_for('index'))
    
    order = Order.query.filter_by(id=order_id, user_id=current_user.id).first()
    if not order:
        return redirect(url_for('orders'))
    
    if order.status == '订单未支付' and order.time_remaining <= 0:
        order.status = '订单已取消'
        db.session.commit()
    
    return render_template('order_detail.html', 
                         current_user=current_user,
                         order=order)


@app.route('/pay_order/<order_id>', methods=['POST'])
def pay_order(order_id):
    current_user = get_current_user()
    if not current_user:
        return redirect(url_for('index'))
    
    order = Order.query.filter_by(id=order_id, user_id=current_user.id).first()
    if not order:
        return redirect(url_for('orders'))
    
    if order.status != '订单未支付':
        flash('该订单无法支付')
        return redirect(url_for('order_detail', order_id=order_id))
    
    if order.time_remaining <= 0:
        order.status = '订单已取消'
        db.session.commit()
        flash('订单已过期，无法支付')
        return redirect(url_for('order_detail', order_id=order_id))
    
    payment_success = request.form.get('payment_success') == 'true'
    
    if payment_success:
        order.status = '订单已支付'
        for item in current_user.cart_items:
            for order_item in order.items:
                if item.product_id == order_item.product_id and item.size == order_item.size:
                    db.session.delete(item)
                    break
        
        db.session.commit()
        flash('支付成功！')
    else:
        flash('支付未成功')
    
    return redirect(url_for('order_detail', order_id=order_id))


@app.route('/order_time_remaining/<order_id>')
def order_time_remaining(order_id):
    order = Order.query.get(order_id)
    if not order:
        return jsonify({'error': 'Order not found'})
    
    return jsonify({
        'time_remaining': order.time_remaining,
        'status': order.status
    })


def init_db():
    db.create_all()
    
    if Category.query.first():
        return
    
    clothing = Category(name='衣物类')
    daily = Category(name='日常用品类')
    food = Category(name='食品类')
    
    db.session.add_all([clothing, daily, food])
    db.session.commit()
    
    clothing_products = [
        Product(
            name='经典白色T恤',
            description='100%纯棉材质，柔软透气，适合春夏穿着。经典简约设计，百搭各种裤装。',
            price=99.00,
            image_url='https://trae-api-cn.mchost.guru/api/ide/v1/text_to_image?prompt=white%20cotton%20t-shirt%20plain%20classic%20style&image_size=square',
            category_id=clothing.id,
            has_sizes=True,
            sizes='S,M,L,XL,XXL'
        ),
        Product(
            name='时尚牛仔夹克',
            description='复古牛仔面料，修身剪裁，适合春秋季节。多个实用口袋，金属纽扣设计。',
            price=299.00,
            image_url='https://trae-api-cn.mchost.guru/api/ide/v1/text_to_image?prompt=denim%20jacket%20fashion%20style%20blue&image_size=square',
            category_id=clothing.id,
            has_sizes=True,
            sizes='S,M,L,XL'
        ),
        Product(
            name='运动休闲裤',
            description='弹性面料，舒适透气，适合运动和日常穿着。侧边口袋设计，抽绳腰头。',
            price=159.00,
            image_url='https://trae-api-cn.mchost.guru/api/ide/v1/text_to_image?prompt=sports%20casual%20pants%20comfortable%20style&image_size=square',
            category_id=clothing.id,
            has_sizes=True,
            sizes='M,L,XL,XXL'
        ),
        Product(
            name='优雅连衣裙',
            description='雪纺面料，飘逸优雅，适合各种场合。修身设计，展现女性魅力。',
            price=399.00,
            image_url='https://trae-api-cn.mchost.guru/api/ide/v1/text_to_image?prompt=elegant%20dress%20chiffon%20fashion%20style&image_size=square',
            category_id=clothing.id,
            has_sizes=True,
            sizes='S,M,L,XL'
        ),
        Product(
            name='保暖羽绒服',
            description='90%白鸭绒填充，轻盈保暖，适合寒冷冬季。连帽设计，防风袖口。',
            price=899.00,
            image_url='https://trae-api-cn.mchost.guru/api/ide/v1/text_to_image?prompt=warm%20down%20jacket%20winter%20fashion%20style&image_size=square',
            category_id=clothing.id,
            has_sizes=True,
            sizes='S,M,L,XL,XXL'
        ),
        Product(
            name='休闲衬衫',
            description='棉质面料，舒适透气，商务休闲两相宜。经典格子图案，百搭时尚。',
            price=199.00,
            image_url='https://trae-api-cn.mchost.guru/api/ide/v1/text_to_image?prompt=casual%20shirt%20plaid%20cotton%20style&image_size=square',
            category_id=clothing.id,
            has_sizes=True,
            sizes='S,M,L,XL,XXL'
        )
    ]
    
    daily_products = [
        Product(
            name='多功能双肩背包',
            description='大容量设计，多隔层收纳，适合日常通勤和短途旅行。防水面料，耐用结实。',
            price=259.00,
            image_url='https://trae-api-cn.mchost.guru/api/ide/v1/text_to_image?prompt=multifunctional%20backpack%20daily%20use%20style&image_size=square',
            category_id=daily.id,
            has_sizes=False
        ),
        Product(
            name='智能保温杯',
            description='304不锈钢内胆，12小时保温保冷。LED温度显示，触摸感应。',
            price=129.00,
            image_url='https://trae-api-cn.mchost.guru/api/ide/v1/text_to_image?prompt=smart%20thermos%20bottle%20modern%20style&image_size=square',
            category_id=daily.id,
            has_sizes=False
        ),
        Product(
            name='无线蓝牙耳机',
            description='蓝牙5.0技术，高清音质，长续航。舒适佩戴，触控操作。',
            price=299.00,
            image_url='https://trae-api-cn.mchost.guru/api/ide/v1/text_to_image?prompt=wireless%20bluetooth%20earphones%20modern%20style&image_size=square',
            category_id=daily.id,
            has_sizes=False
        ),
        Product(
            name='便携式充电宝',
            description='10000mAh大容量，双向快充，LED电量显示。轻薄设计，携带方便。',
            price=159.00,
            image_url='https://trae-api-cn.mchost.guru/api/ide/v1/text_to_image?prompt=portable%20power%20bank%20modern%20style&image_size=square',
            category_id=daily.id,
            has_sizes=False
        ),
        Product(
            name='护眼台灯',
            description='LED光源，无频闪护眼，三档亮度调节。USB充电接口，触控开关。',
            price=199.00,
            image_url='https://trae-api-cn.mchost.guru/api/ide/v1/text_to_image?prompt=eye%20protection%20desk%20lamp%20modern%20style&image_size=square',
            category_id=daily.id,
            has_sizes=False
        ),
        Product(
            name='多功能收纳盒',
            description='多层设计，分类收纳，适合桌面整理。透明可视，防尘防潮。',
            price=79.00,
            image_url='https://trae-api-cn.mchost.guru/api/ide/v1/text_to_image?prompt=multifunctional%20storage%20box%20organizer%20style&image_size=square',
            category_id=daily.id,
            has_sizes=False
        )
    ]
    
    food_products = [
        Product(
            name='进口坚果礼盒',
            description='精选6种进口坚果，新鲜烘焙，营养健康。精美礼盒包装，送礼佳品。',
            price=168.00,
            image_url='https://trae-api-cn.mchost.guru/api/ide/v1/text_to_image?prompt=imported%20nuts%20gift%20box%20premium%20style&image_size=square',
            category_id=food.id,
            has_sizes=False
        ),
        Product(
            name='有机绿茶礼盒',
            description='高山有机茶园种植，手工采摘，传统工艺制作。香气清高，滋味醇爽。',
            price=258.00,
            image_url='https://trae-api-cn.mchost.guru/api/ide/v1/text_to_image?prompt=organic%20green%20tea%20gift%20box%20premium%20style&image_size=square',
            category_id=food.id,
            has_sizes=False
        ),
        Product(
            name='精选咖啡豆',
            description='哥伦比亚单品咖啡豆，中度烘焙，酸度适中，焦糖香气浓郁。现磨现煮风味更佳。',
            price=128.00,
            image_url='https://trae-api-cn.mchost.guru/api/ide/v1/text_to_image?prompt=premium%20coffee%20beans%20colombian%20style&image_size=square',
            category_id=food.id,
            has_sizes=False
        ),
        Product(
            name='进口巧克力礼盒',
            description='比利时进口，72%可可含量，丝滑口感，精美礼盒包装。',
            price=198.00,
            image_url='https://trae-api-cn.mchost.guru/api/ide/v1/text_to_image?prompt=imported%20chocolate%20gift%20box%20belgian%20style&image_size=square',
            category_id=food.id,
            has_sizes=False
        ),
        Product(
            name='五谷杂粮礼盒',
            description='精选8种五谷杂粮，绿色健康，营养丰富。真空包装，新鲜保留。',
            price=138.00,
            image_url='https://trae-api-cn.mchost.guru/api/ide/v1/text_to_image?prompt=five%20grains%20gift%20box%20healthy%20organic%20style&image_size=square',
            category_id=food.id,
            has_sizes=False
        ),
        Product(
            name='进口蜂蜜礼盒',
            description='新西兰进口麦卢卡蜂蜜，纯天然无添加，养胃养生。精美礼盒包装。',
            price=368.00,
            image_url='https://trae-api-cn.mchost.guru/api/ide/v1/text_to_image?prompt=imported%20honey%20gift%20box%20new%20zealand%20manuka%20style&image_size=square',
            category_id=food.id,
            has_sizes=False
        )
    ]
    
    db.session.add_all(clothing_products)
    db.session.add_all(daily_products)
    db.session.add_all(food_products)
    db.session.commit()


with app.app_context():
    init_db()

if __name__ == '__main__':
    app.run(debug=True, port=5000)
